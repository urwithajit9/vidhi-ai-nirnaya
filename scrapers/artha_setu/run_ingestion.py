import os
from docling.document_converter import DocumentConverter
from docling.chunking import HierarchicalChunker
from supabase import create_client
from dotenv import load_dotenv

load_dotenv()
supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
converter = DocumentConverter()
chunker = HierarchicalChunker()


def process_and_upload(file_path, level):
    print(f"⚙️ Processing {level.upper()}: {os.path.basename(file_path)}")
    result = converter.convert(file_path)
    chunks = chunker.chunk(result.document)

    current_parent_id = None
    for chunk in chunks:
        is_heading = chunk.meta.heading_level is not None

        # Logic: P0 Headings become Parents for their own paragraphs.
        # P1/P2 paragraphs can look for a Parent in P0 via metadata search.
        data = {
            "content": chunk.text,
            "doc_level": level,
            "metadata": {
                "source": os.path.basename(file_path),
                "page": chunk.meta.doc_items[0].page_no if chunk.meta.doc_items else 0,
            },
        }

        if is_heading:
            # Insert heading to get its ID
            res = supabase.table("knowledge_base").insert(data).execute()
            current_parent_id = res.data[0]["id"]
        else:
            data["parent_id"] = current_parent_id
            data["embedding"] = generate_embedding(
                chunk.text
            )  # Your embedding function
            supabase.table("knowledge_base").insert(data).execute()


def main():
    # 1. Ingest P0 first (Manuals) to create the "Parent" skeleton
    p0_dir = "./data/P0_Core"
    for f in sorted(os.listdir(p0_dir)):
        process_and_upload(os.path.join(p0_dir, f), "p0")

    # 2. Ingest P1 and P2 (Notifications/Circulars)
    for level in ["p1_notifications", "p2_circulars", "p2_public_notices"]:
        path = f"./data/{level}"
        for f in os.listdir(path):
            process_and_upload(os.path.join(path, f), level[:2])


if __name__ == "__main__":
    main()
