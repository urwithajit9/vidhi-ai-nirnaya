# ITC(HS) Export Policy Parser

Parse ITC(HS) export policy PDFs and sync to Supabase database.

## 📋 Overview

This tool extracts HS codes, descriptions, policies, and conditions from ITC(HS) PDF documents and stores them in a PostgreSQL/Supabase database for easy querying.

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set Up Environment Variables

Create a `.env` file:

```env
user=your_supabase_user
password=your_supabase_password
host=your_supabase_host.supabase.co
port=5432
dbname=postgres
```

### 3. Set Up Database

Run the schema migration:

```bash
psql -h your_host -U your_user -d postgres -f schema_migration.sql
```

Or execute in Supabase SQL Editor:
- Copy contents of `schema_migration.sql`
- Paste into Supabase SQL Editor
- Run the script

### 4. Organize Your PDFs

Create the following directory structure:

```
data/
└── HS_Codes/
    ├── Export/
    │   ├── 1.pdf
    │   ├── 84.pdf
    │   └── ...
    └── Import/
        ├── 1.pdf
        └── ...
```

### 5. Run the Parser

```bash
python itc_hs_parser.py
```

## 📁 File Structure

```
.
├── itc_hs_parser.py          # Main unified parser (recommended)
├── sync_export_policy.py     # Simple export-only parser
├── schema_migration.sql      # Database schema
├── requirements.txt          # Python dependencies
├── .env                      # Database credentials (create this)
└── data/
    └── HS_Codes/
        ├── Export/           # Put export PDFs here
        └── Import/           # Put import PDFs here
```

## 🗄️ Database Schema

```sql
CREATE TABLE itc_hs_master (
    id uuid PRIMARY KEY,
    hs_code varchar(10) NOT NULL,       -- 4, 6, or 8 digit code
    description text,                   -- Product description
    import_policy text,                 -- Free/Restricted/Prohibited
    policy_conditions text,             -- Detailed conditions
    schedule_type text,                 -- 'import' or 'export'
    chapter_num int,                    -- Chapter number (first 2 digits)
    metadata jsonb,                     -- Source file, page, etc.
    created_at timestamp,
    updated_at timestamp,

    UNIQUE (hs_code, schedule_type)
);
```

## 🔍 Sample Queries

### Get all export policies for horses (Chapter 01)

```sql
SELECT hs_code, description, import_policy, policy_conditions
FROM itc_hs_master
WHERE schedule_type = 'export'
  AND chapter_num = 1
ORDER BY hs_code;
```

### Search products by keyword

```sql
SELECT hs_code, description, import_policy
FROM itc_hs_master
WHERE schedule_type = 'export'
  AND description ILIKE '%horse%'
ORDER BY hs_code;
```

### Get policy for specific HS code

```sql
SELECT *
FROM itc_hs_master
WHERE hs_code = '01012100'
  AND schedule_type = 'export';
```

### Count policies by type

```sql
SELECT
    import_policy,
    COUNT(*) as count
FROM itc_hs_master
WHERE schedule_type = 'export'
GROUP BY import_policy
ORDER BY count DESC;
```

### Get all restricted items in a chapter

```sql
SELECT hs_code, description, policy_conditions
FROM itc_hs_master
WHERE schedule_type = 'export'
  AND chapter_num = 84
  AND import_policy = 'Restricted'
ORDER BY hs_code;
```

## 🛠️ Customization

### Change PDF Directory

Edit `itc_hs_parser.py`:

```python
# Line ~350
export_dir = "./your/custom/path/Export"
```

### Process Import Policies

Uncomment in `itc_hs_parser.py`:

```python
import_dir = "./data/HS_Codes/Import"
if os.path.exists(import_dir):
    parser.process_directory(import_dir, schedule_type="import")
```

### Adjust PDF Parsing Settings

Modify table extraction parameters in `parse_pdf()`:

```python
table = page.extract_table({
    "vertical_strategy": "lines",
    "horizontal_strategy": "lines",
    "join_tolerance": 5,        # Adjust these
    "snap_tolerance": 3,        # based on your
    "intersection_tolerance": 3, # PDF structure
})
```

## 📊 Features

✅ Handles both Import and Export policies
✅ Validates HS code format (4, 6, or 8 digits)
✅ Cleans and normalizes text
✅ Tracks source file and page numbers
✅ Prevents duplicates with unique constraint
✅ Auto-updates existing records
✅ Detailed processing statistics
✅ Full-text search support
✅ Indexed for fast queries

## 🐛 Troubleshooting

### "No PDF files found"
- Check directory path is correct
- Ensure PDFs are named with `.pdf` extension

### "Database connection failed"
- Verify `.env` file exists and has correct credentials
- Test connection: `psql -h your_host -U your_user -d postgres`

### "Skipped many rows"
- Normal - includes headers, notes, and invalid data
- Check logs for specific errors

### "No records inserted"
- Verify PDF structure matches expected format
- Check if table header is detected (look for "Itc(hs) Code")
- Try adjusting parsing parameters

## 📝 Notes

- **Column naming**: The database column is called `import_policy` but stores both import and export policies. This is determined by `schedule_type`.
- **Unique constraint**: Same HS code can exist for both import and export (different `schedule_type`).
- **Updates**: Re-running the parser will update existing records with latest data.

## 🔄 Workflow

1. Download ITC(HS) PDFs
2. Organize in `data/HS_Codes/Export` or `Import` folders
3. Run parser: `python itc_hs_parser.py`
4. Query database for HS codes, policies, and conditions

## 📞 Support

For issues or questions:
- Check the logs for specific error messages
- Verify PDF format matches expected structure
- Test with a single PDF first before batch processing