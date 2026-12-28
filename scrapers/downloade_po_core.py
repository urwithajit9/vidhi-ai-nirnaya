import asyncio
from playwright.async_api import async_playwright
import os
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


async def download_dgft_core():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        # Navigate to DGFT Regulatory Updates
        await page.goto("https://www.dgft.gov.in/CP/?opt=ft-policy")

        os.makedirs(DATA_DIR / "core", exist_ok=True)

        # Select all PDF links in the policy table
        links = await page.query_selector_all("a[href$='.pdf']")

        for link in links:
            file_url = await link.get_attribute("href")
            file_name = file_url.split("/")[-1]

            # Start download
            async with page.expect_download() as download_info:
                await link.click()
            download = await download_info.value
            await download.save_as(DATA_DIR / "core" / file_name)
            print(f"✅ Downloaded: {file_name}")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(download_dgft_core())
