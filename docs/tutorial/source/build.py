import base64, re, sys
s = open('tutorial.html', encoding='utf-8').read()
def emb(m):
    data = base64.b64encode(open(m.group(1), 'rb').read()).decode()
    return f"url('data:font/woff2;base64,{data}')"
s = re.sub(r"url\('(assets/[^']+\.woff2)'\)", emb, s)
open('tutorial.build.html', 'w', encoding='utf-8').write(s)
