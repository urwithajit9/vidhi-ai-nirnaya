import asyncio
from datetime import datetime
import os
from pathlib import Path
from playwright.async_api import async_playwright

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# Mapping DGFT URLs for different layers
TARGETS = {
    "notifications": "https://www.dgft.gov.in/CP/?opt=notification",
    "circulars": "https://www.dgft.gov.in/CP/?opt=circular",
    "public_notices": "https://www.dgft.gov.in/CP/?opt=public-notice",
}


async def download_updates(category, url):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        print(f"🔍 Checking {category} at {url}...")
        await page.goto(url, wait_until="networkidle")

        # Create specific folder for category
        base_dir = DATA_DIR / category
        os.makedirs(base_dir, exist_ok=True)

        # Find all rows in the regulatory table
        # DGFT uses a standard table structure for these updates
        rows = await page.query_selector_all("table tr")

        for row in rows[1:11]:  # Just take the latest 10 for now
            cols = await row.query_selector_all("td")
            if len(cols) < 5:
                continue

            notif_num = (await cols[1].inner_text()).replace("/", "-").strip()
            # The site shows DD/MM/YYYY. Slashes in a file name would create folders.
            shown_date = (await cols[4].inner_text()).strip()
            notif_date = datetime.strptime(shown_date, "%d/%m/%Y").date().isoformat()
            download_link = await cols[6].query_selector("a")

            if download_link:
                file_name = f"{notif_num}_{notif_date}.pdf".replace(" ", "_")
                file_path = os.path.join(base_dir, file_name)

                if os.path.exists(file_path):
                    print(f"⏩ Skipping {file_name} (Already exists)")
                    continue

                async with page.expect_download() as download_info:
                    await download_link.click()
                download = await download_info.value
                await download.save_as(file_path)
                print(f"✅ Downloaded {category.upper()}: {file_name}")

        await browser.close()


async def main():
    for cat, url in TARGETS.items():
        await download_updates(cat, url)


if __name__ == "__main__":
    asyncio.run(main())
