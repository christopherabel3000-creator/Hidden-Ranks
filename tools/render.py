# render.py <html file> <out png> <w> <h>
import asyncio, sys, pathlib
from playwright.async_api import async_playwright
async def main(src, out, w, h):
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome", args=["--no-sandbox", "--allow-file-access-from-files"])
        pg = await b.new_page(viewport={"width": w, "height": h})
        await pg.goto(pathlib.Path(src).resolve().as_uri())
        await pg.evaluate("document.fonts.ready"); await pg.wait_for_timeout(500)
        await pg.screenshot(path=out, clip={"x":0,"y":0,"width":w,"height":h})
        await b.close()
asyncio.run(main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])))
