import asyncio
import os
from playwright.async_api import async_playwright

# Mapping DGFT URLs for different layers
TARGETS = {
    "p1_notifications": "https://www.dgft.gov.in/CP/?opt=notification",
    "p2_circulars": "https://www.dgft.gov.in/CP/?opt=circular",
    "p2_public_notices": "https://www.dgft.gov.in/CP/?opt=public-notice",
}


async def download_updates(category, url):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        print(f"🔍 Checking {category} at {url}...")
        await page.goto(url, wait_until="networkidle")

        # Create specific folder for category
        base_dir = f"./data/{category}"
        os.makedirs(base_dir, exist_ok=True)

        # Find all rows in the regulatory table
        # DGFT uses a standard table structure for these updates
        rows = await page.query_selector_all("table tr")

        for row in rows[1:11]:  # Just take the latest 10 for now
            cols = await row.query_selector_all("td")
            if len(cols) < 5:
                continue

            notif_num = (await cols[1].inner_text()).replace("/", "-").strip()
            notif_date = (await cols[4].inner_text()).strip()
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
