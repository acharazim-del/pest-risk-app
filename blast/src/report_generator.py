import html
from datetime import datetime
from .data_models import Tree, EnvironmentalData, RiskAssessment

class ReportGenerator:
    # SECURITY: All user-supplied values MUST be escaped with html.escape() before
    # insertion into HTML templates to prevent Cross-Site Scripting (XSS) attacks.
    # See docs/SECURITY_POLICY.md Rule 3. Do not remove escaping without explicit user consent.

    @staticmethod
    def _esc(value) -> str:
        """Escape a value for safe HTML insertion. Prevents XSS attacks."""
        return html.escape(str(value)) if value is not None else ""

    def generate_html(self, tree: Tree, env: EnvironmentalData, risk: RiskAssessment) -> str:
        date_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        esc = self._esc  # Shorthand for readability
        
        # Determine Color Class for Badge
        badge_class = "bg-green-100 text-green-800"
        if risk.risk_level == "Moderate": badge_class = "bg-yellow-100 text-yellow-800"
        if risk.risk_level == "High": badge_class = "bg-orange-100 text-orange-800"
        if risk.risk_level == "Critical": badge_class = "bg-red-100 text-red-800"

        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Tree Risk Assessment - {esc(tree.species)}</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f3f4f6; padding: 40px; }}
        .container {{ max-width: 800px; margin: 0 auto; background: white; padding: 40px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }}
        h1 {{ color: #111827; margin-bottom: 5px; }}
        h2 {{ color: #374151; border-bottom: 2px solid #e5e7eb; padding-bottom: 10px; margin-top: 30px; }}
        .header {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 20px; }}
        .meta {{ color: #6b7280; font-size: 0.9em; }}
        .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
        .card {{ background: #f9fafb; padding: 15px; border-radius: 6px; border: 1px solid #e5e7eb; }}
        .label {{ font-size: 0.85em; color: #6b7280; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; display: block; margin-bottom: 4px; }}
        .value {{ font-size: 1.1em; color: #111827; font-weight: 500; }}
        .risk-badge {{ display: inline-block; padding: 4px 12px; border-radius: 9999px; font-weight: 600; font-size: 0.9em; }}
        .bg-green-100 {{ background-color: #d1fae5; }} .text-green-800 {{ color: #065f46; }}
        .bg-yellow-100 {{ background-color: #fef3c7; }} .text-yellow-800 {{ color: #92400e; }}
        .bg-orange-100 {{ background-color: #ffedd5; }} .text-orange-800 {{ color: #9a3412; }}
        .bg-red-100 {{ background-color: #fee2e2; }} .text-red-800 {{ color: #991b1b; }}
        
        .score-row {{ display: flex; justify-content: space-between; margin-bottom: 8px; padding-bottom: 8px; border-bottom: 1px dashed #e5e7eb; }}
        .score-val {{ font-weight: bold; }}
        
        .rec-box {{ background-color: #eff6ff; border-left: 4px solid #3b82f6; padding: 15px; margin-top: 20px; }}
        
        @media print {{
            body {{ background: none; padding: 0; }}
            .container {{ box-shadow: none; border: none; padding: 0; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>Tree Risk Assessment</h1>
                <div class="meta">Report generated on {date_str}</div>
            </div>
            <div class="risk-badge {badge_class}">{esc(risk.risk_level.upper())} RISK</div>
        </div>

        <div class="grid">
            <div class="card">
                <span class="label">Tree Species</span>
                <span class="value">{esc(tree.species)}</span>
            </div>
            <div class="card">
                <span class="label">Location</span>
                <span class="value">{esc(tree.location.latitude)}, {esc(tree.location.longitude)}</span>
            </div>
            <div class="card">
                <span class="label">Dimensions</span>
                <div class="value">{esc(tree.dbh_inches)}" DBH</div>
                <div class="meta">{esc(tree.height_feet)}' Height, {esc(tree.canopy_spread_feet)}' Spread</div>
            </div>
            <div class="card">
                <span class="label">Condition</span>
                <span class="value">{esc(tree.condition_score)} / 5</span>
            </div>
        </div>

        <h2>Environmental Context</h2>
        <div class="grid">
            <div class="card">
                <span class="label">Current Weather</span>
                <div class="value">{esc(env.temperature)}&deg;F / {esc(env.humidity)}% Humidity</div>
                <div class="meta">Wind: {esc(env.wind_speed)} mph</div>
            </div>
            <div class="card">
                <span class="label">Forecast</span>
                <div class="value" style="font-size: 0.9em;">{esc(env.forecast_short_term)}</div>
            </div>
            <div class="card" style="grid-column: span 2;">
                <span class="label">Site Factors</span>
                <div class="value" style="font-size: 0.95em;">
                    Roadway: {['None', 'Mild', 'Mod', 'Extreme'][tree.context_factors.proximity_to_roadway]} &bull; 
                    Structure: {['None', 'Mild', 'Mod', 'Extreme'][tree.context_factors.proximity_to_structure]} &bull; 
                    Root Disturbance: {['None', 'Mild', 'Mod', 'Extreme'][tree.context_factors.rootzone_disturbance]}
                </div>
            </div>
        </div>
        
        <div class="section">
             <h2>Soil Analysis</h2>
             {self._generate_soil_section(env)}
        </div>

        <h2>Risk Analysis</h2>
        <div class="card">
            <div class="score-row">
                <span>Drought Susceptibility</span>
                <span class="score-val">{risk.drought_susceptibility} / 10</span>
            </div>
            <div class="score-row">
                <span>Structural Risk</span>
                <span class="score-val">{risk.structural_risk} / 10</span>
            </div>
            <div class="score-row">
                <span>Pest & Disease Risk</span>
                <span class="score-val">{risk.pest_risk_score} / 10</span>
            </div>
            
            <div style="margin-top: 20px; border-top: 1px solid #e5e7eb; padding-top: 15px;">
                <span class="label">Identified Risk Factors</span>
                <ul style="margin: 5px 0 0 20px; font-size: 0.9em; color: #374151;">
                    {''.join([f'<li>{esc(factor)}</li>' for factor in risk.risk_factors]) if risk.risk_factors else '<li>No major risk factors identified.</li>'}
                </ul>
            </div>
            
             <div style="margin-top: 15px;">
                <strong>Pest Analysis:</strong> <span style="font-size: 0.9em; color: #4b5563;">{esc(risk.pest_risk_analysis)}</span>
            </div>
        </div>

        <h2>Historical Context (Last 10 Years)</h2>
        <div class="grid">
            <div class="card">
                <span class="label">Recent Drought Events</span>
                <ul style="margin: 5px 0 0 20px; font-size: 0.9em; color: #374151;">
                    {''.join([f'<li>{esc(d)}</li>' for d in risk.recent_droughts]) if risk.recent_droughts else '<li>No recent severe drought events logged for this region.</li>'}
                </ul>
            </div>
            <div class="card">
                <span class="label">Recent Pest Outbreaks</span>
                <ul style="margin: 5px 0 0 20px; font-size: 0.9em; color: #374151;">
                    {''.join([f'<li>{esc(p)}</li>' for p in risk.recent_pest_outbreaks]) if risk.recent_pest_outbreaks else '<li>No widespread outbreaks logged recently.</li>'}
                </ul>
            </div>
        </div>

        <div class="rec-box">
            <span class="label" style="color: #1e40af; margin-bottom: 8px;">Recommendations</span>
            <div class="value" style="font-size: 1em; line-height: 1.5;">{esc(risk.recommendations)}</div>
        </div>
        
    </div>
</body>
</html>
        """
        return html

    def _generate_soil_section(self, env: EnvironmentalData) -> str:
        if not env.soil:
            return "<p>Soil data not requested or unavailable.</p>"
        
        return f"""
        <div class="card">
             <p><strong>Map Unit Name:</strong> {self._esc(env.soil.map_unit_name)}</p>
             <p><strong>Details:</strong> {self._esc(env.soil.details)}</p>
            <ul style="margin-top: 10px;">
                <li><a href="{env.soil.usda_url}" target="_blank" style="color: #2563eb; text-decoration: underline;">Open USDA Web Soil Survey</a></li>
                <li><a href="{env.soil.soilweb_url}" target="_blank" style="color: #2563eb; text-decoration: underline;">Open UC Davis SoilWeb (Interactive Map)</a></li>
            </ul>
        </div>
        """
