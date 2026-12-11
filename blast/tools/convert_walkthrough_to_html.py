import re
import os

def convert_md_to_html(md_path, html_path):
    with open(md_path, 'r', encoding='utf-8') as f:
        md_content = f.read()

    # Basic CSS for clean printing
    css = """
    <style>
        body { font-family: sans-serif; line-height: 1.6; max-width: 800px; margin: 0 auto; padding: 20px; }
        h1, h2, h3 { color: #2c3e50; }
        h1 { border-bottom: 2px solid #eee; padding-bottom: 10px; }
        h2 { border-bottom: 1px solid #eee; padding-bottom: 5px; margin-top: 30px; }
        code { background: #f4f4f4; padding: 2px 5px; border-radius: 3px; font-family: monospace; }
        pre { background: #f4f4f4; padding: 10px; border-radius: 5px; overflow-x: auto; }
        ul { padding-left: 20px; }
        li { margin-bottom: 5px; }
        img { max-width: 100%; height: auto; border: 1px solid #ddd; border-radius: 5px; margin: 10px 0; }
        hr { border: 0; height: 1px; background: #ccc; margin: 30px 0; }
        @media print {
            body { max-width: 100%; padding: 0; }
            a { text-decoration: none; color: black; }
        }
    </style>
    """

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Walkthrough</title>
        {css}
    </head>
    <body>
    """

    # Parse MD line by line (state machine for blocks)
    lines = md_content.splitlines()
    print(f"DEBUG: Read {len(md_content)} bytes, {len(lines)} lines.")
    in_code_block = False
    in_list = False
    
    for line in lines:
        # Code Blocks
        if line.strip().startswith('```'):
            if in_code_block:
                html_content += "</pre>\n"
                in_code_block = False
            else:
                html_content += "<pre>\n"
                in_code_block = True
            continue
        
        if in_code_block:
            html_content += line + "\n"
            continue

        # Headers
        if line.startswith('# '):
            html_content += f"<h1>{line[2:]}</h1>\n"
            continue
        if line.startswith('## '):
            html_content += f"<h2>{line[3:]}</h2>\n"
            continue
        if line.startswith('### '):
            html_content += f"<h3>{line[4:]}</h3>\n"
            continue
            
        # Lists
        if line.strip().startswith('- '):
            if not in_list:
                html_content += "<ul>\n"
                in_list = True
            item = line.strip()[2:]
            # Bold processing
            item = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', item)
            # Link processing [text](url)
            item = re.sub(r'\[(.*?)\]\((.*?)\)', r'<a href="\2">\1</a>', item)
            html_content += f"<li>{item}</li>\n"
            continue
        else:
            if in_list:
                html_content += "</ul>\n"
                in_list = False

        # Images ![alt](src)
        img_match = re.match(r'!\[(.*?)\]\((.*?)\)', line)
        if img_match:
            alt, src = img_match.groups()
            html_content += f'<img src="{src}" alt="{alt}">\n<div style="font-size:0.9em;color:#666;text-align:center">{alt}</div>\n'
            continue
            
        # Horizontal Rule
        if line.strip() == '---':
            html_content += "<hr>\n"
            continue
            
        # Empty lines
        if not line.strip():
            continue

        # Paragraphs
        p_text = line
        p_text = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', p_text)
        p_text = re.sub(r'\[(.*?)\]\((.*?)\)', r'<a href="\2">\1</a>', p_text)
        html_content += f"<p>{p_text}</p>\n"

    if in_list:
        html_content += "</ul>\n"

    html_content += """
    </body>
    </html>
    """
    
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print(f"Successfully converted {md_path} to {html_path}")

if __name__ == "__main__":
    brain_path = r"C:\\Users\\Andrew\\.gemini\\antigravity\\brain\\c441593b-b64a-4515-bff3-193afcdda02b"
    md_file = os.path.join(brain_path, "walkthrough.md")
    html_file = os.path.join(brain_path, "walkthrough.html")
    
    if os.path.exists(md_file):
        convert_md_to_html(md_file, html_file)
    else:
        print(f"Error: {md_file} not found.")
