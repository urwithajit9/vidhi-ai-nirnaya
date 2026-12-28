import asyncio
import os
from pathlib import Path
from playwright.async_api import async_playwright


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


async def download_hs_codes():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=500)
        context = await browser.new_context(accept_downloads=True)
        page = await context.new_page()

        print("🔗 Navigating to DGFT Portal...")
        await page.goto(
            "https://www.dgft.gov.in/CP/?opt=itchs-import-export",
            wait_until="networkidle",
        )

        os.makedirs(DATA_DIR / "hs_codes" / "import", exist_ok=True)

        # Wait for the table to load
        await page.wait_for_selector("table tr", timeout=30000)

        # Get all 'View' links
        view_links = page.locator("table tr td a:has-text('View')")
        count = await view_links.count()
        print(f"📂 Found {count} chapters in the table.")

        for i in range(count):
            try:
                # Get the current link
                current_link = view_links.nth(i)
                await current_link.scroll_into_view_if_needed()

                print(f"📥 Attempting Chapter {i+1}...")

                # Approach 1: Try to extract PDF URL directly from onclick handler
                try:
                    onclick_js = await current_link.get_attribute("onclick")
                    if onclick_js:
                        # Extract URL from JavaScript function
                        import re

                        match = re.search(r"openPdf\('([^']+)'\)", onclick_js)
                        if match:
                            pdf_url = match.group(1)
                            # Fix URL if needed
                            if pdf_url.startswith("/"):
                                pdf_url = f"https://www.dgft.gov.in{pdf_url}"
                            elif not pdf_url.startswith("http"):
                                pdf_url = f"https://www.dgft.gov.in/CP/{pdf_url}"

                            print(f"   Extracted PDF URL: {pdf_url}")

                            # Open new tab with PDF
                            pdf_page = await context.new_page()
                            await pdf_page.goto(pdf_url, wait_until="networkidle")

                            # Wait for PDF to load and trigger download
                            await pdf_page.wait_for_timeout(2000)

                            # Try to get the PDF content
                            try:
                                # Look for iframe or embed with PDF
                                pdf_frame = pdf_page.frame_locator("iframe")
                                if await pdf_frame.count() > 0:
                                    # PDF is in iframe
                                    src = await pdf_frame.locator(
                                        "iframe"
                                    ).get_attribute("src")
                                    if src and src.endswith(".pdf"):
                                        await pdf_page.goto(
                                            src, wait_until="networkidle"
                                        )
                                        await pdf_page.wait_for_timeout(1000)
                                else:
                                    # Check for direct PDF link in page
                                    pdf_link = await pdf_page.locator(
                                        'a[href$=".pdf"]'
                                    ).first
                                    if await pdf_link.count() > 0:
                                        href = await pdf_link.get_attribute("href")
                                        if href:
                                            await pdf_page.goto(
                                                href, wait_until="networkidle"
                                            )
                                            await pdf_page.wait_for_timeout(1000)
                            except:
                                pass

                            # Try to intercept PDF download
                            async with pdf_page.expect_download(
                                timeout=15000
                            ) as download_info:
                                # Try to trigger download by pressing Ctrl+S or right-click save
                                await pdf_page.keyboard.press("Control+S")
                                await pdf_page.wait_for_timeout(2000)

                            try:
                                download = await download_info.value
                                save_path = f"{DATA_DIR}/hs_codes/import/Chapter_{i+1}.pdf"
                                await download.save_as(save_path)
                                print(f"✅ Saved to: {save_path}")
                            except:
                                # Alternative: Save the page content as PDF
                                save_path = f"{DATA_DIR}/hs_codes/import/Chapter_{i+1}.pdf"
                                await pdf_page.pdf(path=save_path)
                                print(f"✅ Saved screenshot to: {save_path}")

                            await pdf_page.close()
                            continue
                except Exception as e:
                    print(f"   Direct URL extraction failed: {str(e)}")

                # Approach 2: Try clicking and handling new tab
                try:
                    async with context.expect_page(timeout=15000) as new_page_info:
                        await current_link.click()

                    pdf_page = await new_page_info.value
                    await pdf_page.wait_for_load_state("networkidle")
                    await pdf_page.wait_for_timeout(2000)

                    # Check if page has PDF
                    page_url = pdf_page.url
                    if page_url.endswith(".pdf"):
                        # Direct PDF - trigger download
                        async with pdf_page.expect_download(
                            timeout=15000
                        ) as download_info:
                            await pdf_page.goto(page_url)

                        download = await download_info.value
                        save_path = f"{DATA_DIR}/hs_codes/import/Chapter_{i+1}.pdf"
                        await download.save_as(save_path)
                        print(f"✅ Saved to: {save_path}")
                    else:
                        # Page with embedded PDF - try to extract
                        pdf_frame = pdf_page.frame_locator("iframe")
                        if await pdf_frame.count() > 0:
                            src = await pdf_frame.locator("iframe").get_attribute("src")
                            if src and src.endswith(".pdf"):
                                # Navigate to direct PDF URL
                                new_pdf_page = await context.new_page()
                                await new_pdf_page.goto(src, wait_until="networkidle")

                                async with new_pdf_page.expect_download(
                                    timeout=15000
                                ) as download_info:
                                    await new_pdf_page.goto(src)

                                download = await download_info.value
                                save_path = f"{DATA_DIR}/hs_codes/import/Chapter_{i+1}.pdf"
                                await download.save_as(save_path)
                                await new_pdf_page.close()
                                print(f"✅ Saved to: {save_path}")
                        else:
                            # Fallback: Save as screenshot PDF
                            save_path = f"{DATA_DIR}/hs_codes/import/Chapter_{i+1}.pdf"
                            await pdf_page.pdf(path=save_path)
                            print(f"✅ Saved screenshot to: {save_path}")

                    await pdf_page.close()

                except Exception as e:
                    print(f"   Click method failed: {str(e)}")

                    # Approach 3: Fallback - save page as PDF screenshot
                    try:
                        save_path = f"{DATA_DIR}/hs_codes/import/Chapter_{i+1}.pdf"

                        # Open in new tab and save
                        pdf_page = await context.new_page()
                        await pdf_page.goto(
                            f"https://www.dgft.gov.in/CP/?opt=itchs-import-export&flag=import&id={i+1}",
                            wait_until="networkidle",
                        )
                        await pdf_page.wait_for_timeout(2000)
                        await pdf_page.pdf(path=save_path)
                        await pdf_page.close()
                        print(f"✅ Saved fallback PDF: {save_path}")
                    except Exception as fallback_e:
                        print(
                            f"❌ All methods failed for Chapter {i+1}: {str(fallback_e)}"
                        )

            except Exception as e:
                print(f"⚠️ Failed Chapter {i+1}: {str(e)}")

            # Wait between downloads to avoid rate limiting
            await asyncio.sleep(1)

        await browser.close()


if __name__ == "__main__":
    asyncio.run(download_hs_codes())
