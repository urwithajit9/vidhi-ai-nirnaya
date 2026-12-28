import asyncio
from playwright.async_api import async_playwright
import os
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


CORE_LINKS = {
    # "HBP_Full": "https://content.dgft.gov.in/Website/dgftprod/e1cb52ea-0c3a-4c2a-8cd7-dd992e9bdc98/HBP_2023.pdf",
    # "Customs_Manual_2025": "https://mumbaicustomszone3.gov.in/customs-manual",  # Scrapes the latest PDF link
    "SCOMET_Regs_2026": "https://www.dhruvaadvisors.com/wp-content/uploads/2026/01/Dhruva-Scomet-Booklet-2026.pdf",  # High-quality OCR version
}


async def download_remaining_p0():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        os.makedirs(DATA_DIR / "core", exist_ok=True)

        for name, url in CORE_LINKS.items():
            print(f"📡 Fetching {name}...")
            if url.endswith(".pdf"):
                # Direct download
                os.system(f"wget -O '{DATA_DIR}/core/{name}.pdf' {url}")
            else:
                # Page scraping for dynamic link (Customs Manual)
                await page.goto(url)
                pdf_link = await page.query_selector(
                    "a:has-text('Customs Manual 2025')"
                )
                if pdf_link:
                    async with page.expect_download() as download_info:
                        await pdf_link.click()
                    download = await download_info.value
                    await download.save_as(DATA_DIR / "core" / f"{name}.pdf")
            print(f"✅ {name} secured.")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(download_remaining_p0())
