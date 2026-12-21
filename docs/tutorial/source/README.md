# Regenerating the tutorial PDF

The PDF is built from real screenshots of a throwaway copy of the platform.

1. Start an isolated stack on port 8090 (separate project, its own database):
   `WEB_PORT=8090 OLLAMA_BASE_URL=http://workbook-ollama-1:11434/v1 docker compose -p wbdocs up -d db redis migrate api worker web`
   then `docker network connect wbdocs_default workbook-ollama-1` so it reuses the existing Ollama models.
2. `pip install playwright pypdf pillow` (Playwright drives the installed Microsoft Edge, no browser download).
3. `python capture.py all` — creates the demo admin, data and screenshots in `shots/`
   (a random demo password is kept in `creds.json`, never in the PDF).
4. Convert `shots/*.png` to `img/*.jpg` (plus `-crop` versions of dialogs), copy the fonts from
   `web/node_modules/@fontsource*` into `assets/`, run `python build.py` (embeds fonts), and print
   `tutorial.build.html` to PDF with `msedge --headless=new --no-pdf-header-footer --print-to-pdf=...`.
5. Tear down: `docker network disconnect wbdocs_default workbook-ollama-1 && docker compose -p wbdocs down -v`.
