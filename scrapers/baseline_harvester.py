import os
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

# Configuration
BASE_URL = "https://www.dgft.gov.in/CP/?opt=notification"
DOWNLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "baseline"

if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)


def download_dgft_baseline():
    with sync_playwright() as p:
        # Launch browser (headed=True if you want to see it work)
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        print(f"🌐 Navigating to {BASE_URL}...")
        page.goto(BASE_URL, wait_until="networkidle")

        # Wait for the table to render
        page.wait_for_selector("table.table")

        # Get all download links (usually in the 'Attachment' column)
        # DGFT uses a specific structure: The 6th column usually has the 'Download' link
        rows = page.query_selector_all("tr")

        print(f"📊 Found {len(rows)} potential documents. Starting download...")

        for i, row in enumerate(rows[1:21]):  # Limit to top 20 for baseline testing
            try:
                # Find the 'Download' link in the row
                download_link = row.query_selector("a:has-text('Download')")
                title_cell = row.query_selector(
                    "td:nth-child(4)"
                )  # Notification Description

                if download_link and title_cell:
                    title = title_cell.inner_text().strip()[:50].replace(" ", "_")

                    # Start waiting for download before clicking
                    with page.expect_download() as download_info:
                        download_link.click()

                    download = download_info.value
                    file_path = os.path.join(DOWNLOAD_DIR, f"{title}.pdf")
                    download.save_as(file_path)
                    print(f"✅ Saved: {file_path}")

                    # Small sleep to be polite to the server
                    time.sleep(1)
            except Exception as e:
                print(f"⚠️ Skipping row {i} due to error: {e}")

        browser.close()


if __name__ == "__main__":
    download_dgft_baseline()
