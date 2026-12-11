import logging
import re
import time
from collections import defaultdict
from typing import Dict, Optional

import requests

from .data_models import SoilData

logger = logging.getLogger(__name__)

USDA_SDA_URL = "https://sdmdataaccess.sc.egov.usda.gov/tabular/post.rest"
SOILWEB_REFLECTOR_URL = "https://casoilresource.lawr.ucdavis.edu/soil_web/reflector_api/soils.php"


class SoilService:
    def fetch_soil_data(self, lat: float, lon: float) -> SoilData:
        """
        Fetches USDA SSURGO soil survey properties for (lat, lon).
        Strategy:
        1. Query USDA Soil Data Access (SDA) directly using spatial WKT intersection
           to retrieve mapunit, major components (weighted by comppct_r), drainage class,
           hydrologic group, horizons (0-100 cm AWS, sand %, clay %), and restrictive layers.
        2. Fallback to UC Davis SoilWeb Reflector for mukey if direct spatial lookup fails.
        """
        # SECURITY: Enforce strict float types before embedding coordinates in WKT.
        lat_f = float(lat)
        lon_f = float(lon)
        if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
            raise ValueError(f"Invalid coordinates: lat={lat_f}, lon={lon_f}")

        usda_url = "https://websoilsurvey.sc.egov.usda.gov/App/WebSoilSurvey.aspx"
        soilweb_url = f"https://casoilresource.lawr.ucdavis.edu/gmap/?loc={lat_f},{lon_f},z15"

        sda = None
        mukey = self._fetch_mukey_from_reflector(lat_f, lon_f)
        if mukey:
            sda = self._fetch_details_from_sda(mukey)
        if not sda:
            sda = self._fetch_details_by_coords(lat_f, lon_f)

        if not sda:
            return SoilData(
                map_unit_name="Unknown Soil Type",
                usda_url=usda_url,
                soilweb_url=soilweb_url,
                details="Soil survey data not automatically retrieved.",
            )

        mukey = sda.get("mukey")
        if mukey:
            soilweb_url = (
                f"https://casoilresource.lawr.ucdavis.edu/soil_web/ssurgo.php"
                f"?action=explain_mapunit&mukey={int(mukey)}"
            )

        map_unit_name = f"{sda['muname']} ({sda['musym']})"
        detail_parts = []
        if sda.get("component_summary"):
            detail_parts.append(sda["component_summary"])
        if sda.get("drainage_class"):
            detail_parts.append(sda["drainage_class"])
        detail_parts.append(f"Sand: {sda['sand_pct']}%")
        detail_parts.append(f"AWS(0-100cm): {sda['aws_0_100']} cm")
        if sda.get("restrictive_layer") and sda.get("restrictive_depth_cm") is not None:
            detail_parts.append(
                f"Restriction: {sda['restrictive_layer']} @ {sda['restrictive_depth_cm']:.0f} cm"
            )

        return SoilData(
            map_unit_name=map_unit_name,
            usda_url=usda_url,
            soilweb_url=soilweb_url,
            details=" | ".join(detail_parts),
            sand_pct=sda["sand_pct"],
            clay_pct=sda["clay_pct"],
            aws_0_100=sda["aws_0_100"],
            depth_cm=sda["depth_cm"],
            dominant_component=sda["dominant_component"],
            drainage_class=sda["drainage_class"],
            hydrologic_group=sda["hydrologic_group"],
            restrictive_layer=sda["restrictive_layer"],
            restrictive_depth_cm=sda["restrictive_depth_cm"],
            component_summary=sda["component_summary"],
            mukey=str(mukey) if mukey else None,
        )

    def _fetch_mukey_from_reflector(self, lat: float, lon: float) -> Optional[str]:
        try:
            resp = requests.get(
                SOILWEB_REFLECTOR_URL,
                params={"what": "mapunit", "lat": lat, "lon": lon},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=10,
            )
            if resp.status_code == 200:
                match = re.search(r"mukey=(\d+)", resp.text)
                if match:
                    return match.group(1)
        except Exception as e:
            logger.warning("SoilWeb reflector lookup failed: %s", e)
        return None

    def _run_sda_query(self, query: str) -> Optional[dict]:
        # Collapse extra whitespace/newlines; USDA SDA WAF is happier with clean single-line SQL.
        clean_sql = " ".join(query.split())
        for attempt in range(2):
            try:
                resp = requests.post(
                    USDA_SDA_URL,
                    data={"query": clean_sql, "format": "JSON+COLUMNNAME"},
                    timeout=15,
                )
                if resp.status_code == 200 and "application/json" in resp.headers.get(
                    "Content-Type", ""
                ):
                    return resp.json()
                logger.warning(
                    "USDA SDA non-JSON response (attempt=%d, status=%s)",
                    attempt + 1,
                    resp.status_code,
                )
            except Exception as e:
                logger.warning("USDA SDA query failed (attempt=%d): %s", attempt + 1, e)
            if attempt == 0:
                time.sleep(0.4)
        return None

    def _fetch_details_by_coords(self, lat: float, lon: float) -> Optional[Dict]:
        # SECURITY: lat and lon are validated floats (Rule 1).
        where_clause = (
            "m.mukey IN ("
            f"SELECT mukey FROM SDA_Get_Mukey_from_intersection_with_WktWgs84('point({lon:.6f} {lat:.6f})')"
            ")"
        )
        return self._query_and_aggregate(where_clause)

    def _fetch_details_from_sda(self, mukey: str) -> Optional[Dict]:
        # SECURITY: int(mukey) prevents SQL injection (docs/SECURITY_POLICY.md Rule 1).
        safe_mukey = int(mukey)
        where_clause = f"m.mukey = '{safe_mukey}'"
        return self._query_and_aggregate(where_clause)

    def _query_and_aggregate(self, where_clause: str) -> Optional[Dict]:
        # NOTE: SQL Server uses '--' for comments; never put Python '#' comments inside T-SQL.
        horizon_query = f"""
            SELECT
                m.mukey, m.muname, m.musym,
                c.cokey, c.compname, c.comppct_r, c.drainagecl, c.hydgrp,
                cr.reskind, cr.resdept_r,
                ch.hzdept_r, ch.hzdepb_r, ch.sandtotal_r, ch.claytotal_r, ch.awc_r
            FROM mapunit AS m
            INNER JOIN component AS c ON c.mukey = m.mukey
            LEFT JOIN chorizon AS ch ON ch.cokey = c.cokey
            OUTER APPLY (
                SELECT TOP 1 reskind, resdept_r
                FROM corestrictions
                WHERE cokey = c.cokey
                ORDER BY resdept_r ASC
            ) AS cr
            WHERE {where_clause}
              AND c.majcompflag = 'Yes'
            ORDER BY c.comppct_r DESC, c.cokey, ch.hzdept_r
        """
        data = self._run_sda_query(horizon_query)
        if not data or "Table" not in data or len(data["Table"]) <= 1:
            return None

        cols = data["Table"][0]
        rows = data["Table"][1:]
        idx = {name: i for i, name in enumerate(cols)}

        mukey = rows[0][idx["mukey"]]
        muname = rows[0][idx["muname"]] or "Unknown"
        musym = rows[0][idx["musym"]] or "N/A"

        restrictions_by_cokey: Dict[str, tuple[str, float]] = {}
        for row in rows:
            ck = str(row[idx["cokey"]])
            if ck not in restrictions_by_cokey and row[idx["resdept_r"]] is not None:
                try:
                    restrictions_by_cokey[ck] = (
                        row[idx["reskind"]] or "Restrictive layer",
                        float(row[idx["resdept_r"]]),
                    )
                except (TypeError, ValueError):
                    pass

        # Group horizons by component so multi-component soil complexes don't double-count AWS
        comp_meta: Dict[str, dict] = {}
        comp_horizons: Dict[str, list] = defaultdict(list)

        for row in rows:
            cokey = str(row[idx["cokey"]])
            if cokey not in comp_meta:
                try:
                    pct = float(row[idx["comppct_r"]]) if row[idx["comppct_r"]] is not None else 0.0
                except (TypeError, ValueError):
                    pct = 0.0
                comp_meta[cokey] = {
                    "compname": row[idx["compname"]] or "Unknown",
                    "comppct": pct,
                    "drainagecl": row[idx["drainagecl"]] or "",
                    "hydgrp": row[idx["hydgrp"]] or "",
                }
            comp_horizons[cokey].append(row)

        # Compute per-component 0-100cm metrics, then weight by comppct_r
        weighted_sand = 0.0
        sand_weight_sum = 0.0
        weighted_clay = 0.0
        clay_weight_sum = 0.0
        weighted_aws = 0.0
        aws_weight_sum = 0.0
        weighted_depth = 0.0
        depth_weight_sum = 0.0

        ordered_comps = sorted(
            comp_meta.items(), key=lambda kv: kv[1]["comppct"], reverse=True
        )
        dominant_cokey, dominant_info = ordered_comps[0]

        for cokey, meta in ordered_comps:
            weight = meta["comppct"] if meta["comppct"] > 0 else 1.0
            c_sand_num = 0.0
            c_sand_den = 0.0
            c_clay_num = 0.0
            c_clay_den = 0.0
            c_aws = 0.0
            c_has_aws = False
            c_max_depth = 0.0

            for row in comp_horizons[cokey]:
                try:
                    top = float(row[idx["hzdept_r"]]) if row[idx["hzdept_r"]] is not None else None
                    bot = float(row[idx["hzdepb_r"]]) if row[idx["hzdepb_r"]] is not None else None
                except (TypeError, ValueError):
                    continue
                if top is None or bot is None or bot <= top:
                    continue

                c_max_depth = max(c_max_depth, bot)
                i_top = max(0.0, top)
                i_bot = min(100.0, bot)
                if i_bot <= i_top:
                    continue
                eff_thick = i_bot - i_top

                if row[idx["sandtotal_r"]] is not None:
                    try:
                        c_sand_num += float(row[idx["sandtotal_r"]]) * eff_thick
                        c_sand_den += eff_thick
                    except (TypeError, ValueError):
                        pass

                if row[idx["claytotal_r"]] is not None:
                    try:
                        c_clay_num += float(row[idx["claytotal_r"]]) * eff_thick
                        c_clay_den += eff_thick
                    except (TypeError, ValueError):
                        pass

                if row[idx["awc_r"]] is not None:
                    try:
                        c_aws += float(row[idx["awc_r"]]) * eff_thick
                        c_has_aws = True
                    except (TypeError, ValueError):
                        pass

            # Use shallowest restrictive depth if shallower than reported profile depth
            effective_depth = c_max_depth
            if cokey in restrictions_by_cokey:
                res_depth = restrictions_by_cokey[cokey][1]
                if effective_depth == 0.0 or res_depth < effective_depth:
                    effective_depth = res_depth

            if c_sand_den > 0:
                weighted_sand += (c_sand_num / c_sand_den) * weight
                sand_weight_sum += weight
            if c_clay_den > 0:
                weighted_clay += (c_clay_num / c_clay_den) * weight
                clay_weight_sum += weight
            if c_has_aws:
                weighted_aws += c_aws * weight
                aws_weight_sum += weight
            if effective_depth > 0:
                weighted_depth += effective_depth * weight
                depth_weight_sum += weight

        dom_restriction = restrictions_by_cokey.get(dominant_cokey)
        comp_summary = ", ".join(
            f"{m['compname']} ({m['comppct']:.0f}%)" for _, m in ordered_comps[:3]
        )

        return {
            "mukey": str(mukey),
            "muname": muname,
            "musym": musym,
            "sand_pct": round(weighted_sand / sand_weight_sum, 1) if sand_weight_sum > 0 else 0.0,
            "clay_pct": round(weighted_clay / clay_weight_sum, 1) if clay_weight_sum > 0 else 0.0,
            "aws_0_100": round(weighted_aws / aws_weight_sum, 2) if aws_weight_sum > 0 else 0.0,
            "depth_cm": round(weighted_depth / depth_weight_sum, 1) if depth_weight_sum > 0 else 0.0,
            "dominant_component": dominant_info["compname"],
            "drainage_class": dominant_info["drainagecl"],
            "hydrologic_group": dominant_info["hydgrp"],
            "restrictive_layer": dom_restriction[0] if dom_restriction else "",
            "restrictive_depth_cm": dom_restriction[1] if dom_restriction else None,
            "component_summary": comp_summary,
        }
