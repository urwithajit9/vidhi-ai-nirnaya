# Visual Architecture Guide for Artha-Setu

Here are comprehensive diagrams to visualize the entire RAG pipeline architecture:

## 1. High-Level System Architecture

```mermaid
graph TB
    subgraph "Data Sources"
        DGFT[DGFT Portal<br/>dgft.gov.in]
        CBIC[CBIC Portal<br/>cbic.gov.in]
    end

    subgraph "Ingestion Layer"
        Scraper[Playwright Scraper<br/>baseline_harvester.py]
        Storage[(Local PDF Storage<br/>./baseline_data/)]
    end

    subgraph "Processing Layer"
        Parser[Docling Parser<br/>PDF → Markdown]
        Chunker[Text Chunker<br/>Split Documents]
        Embedder[Sentence Transformer<br/>all-MiniLM-L6-v2]
    end

    subgraph "Storage Layer"
        Supabase[(Supabase<br/>PostgreSQL + pgvector)]
    end

    subgraph "Application Layer"
        API[Search API<br/>Nirnaya]
        UI[Chat Interface<br/>Vidhi AI]
    end

    DGFT -->|HTTPS| Scraper
    CBIC -->|HTTPS| Scraper
    Scraper -->|Download PDFs| Storage
    Storage -->|Read Files| Parser
    Parser -->|Markdown Text| Chunker
    Chunker -->|Text Chunks| Embedder
    Embedder -->|384-dim Vectors| Supabase
    Parser -->|Metadata| Supabase
    Supabase -->|Vector Search| API
    API -->|Context| UI
    UI -->|Query| API

    classDef source fill:#FFE6E6,stroke:#CC0000,stroke-width:2px
    classDef process fill:#E6F3FF,stroke:#0066CC,stroke-width:2px
    classDef storage fill:#E6FFE6,stroke:#00CC00,stroke-width:2px
    classDef app fill:#FFF4E6,stroke:#FF9900,stroke-width:2px

    class DGFT,CBIC source
    class Scraper,Parser,Chunker,Embedder process
    class Storage,Supabase storage
    class API,UI app
```

## 2. Detailed Data Flow Sequence

```mermaid
sequenceDiagram
    actor User
    participant Harvester as Playwright Harvester
    participant DGFT as DGFT Website
    participant FileSystem as Local Storage
    participant Ingestor as Ingestion Pipeline
    participant Docling as Docling Parser
    participant STrans as Sentence Transformer
    participant Supabase as Supabase DB

    User->>Harvester: Run baseline_harvester.py
    Harvester->>DGFT: Navigate to notifications page
    DGFT-->>Harvester: Load JavaScript table

    loop For each notification
        Harvester->>DGFT: Click download link
        DGFT-->>Harvester: Stream PDF file
        Harvester->>FileSystem: Save PDF
    end

    Harvester-->>User: Download complete (20 PDFs)

    User->>Ingestor: Run ingest_baseline.py

    loop For each PDF
        Ingestor->>FileSystem: Read PDF file
        FileSystem-->>Ingestor: Binary PDF data

        Ingestor->>Docling: Convert PDF
        Docling-->>Ingestor: Markdown with tables

        Ingestor->>Ingestor: Split into chunks

        loop For each chunk
            Ingestor->>STrans: Encode text
            STrans-->>Ingestor: 384-dim vector

            Ingestor->>Supabase: INSERT (content, metadata, vector)
            Supabase-->>Ingestor: Success (UUID)
        end
    end

    Ingestor-->>User: Ingestion complete
```

## 3. RAG Query Flow

```mermaid
sequenceDiagram
    actor User
    participant UI as Chat Interface
    participant API as Search API
    participant Embedder as Embedding Model
    participant Supabase as Vector DB
    participant LLM as Claude/GPT

    User->>UI: "Are there duty exemptions for electronics?"
    UI->>API: POST /query

    API->>Embedder: Encode query
    Embedder-->>API: Query vector [0.23, -0.45, ...]

    API->>Supabase: Similarity search (cosine distance)
    Supabase-->>API: Top 5 relevant chunks

    Note over API: Chunk 1: "Notification 12/2024...<br/>Electronics exemption..."
    Note over API: Chunk 2: "Circular 45/2024...<br/>Duty concessions for..."

    API->>API: Build prompt with context

    API->>LLM: Generate response with context
    LLM-->>API: Grounded answer

    API->>UI: Response + sources
    UI->>User: Display answer with citations
```

## 4. Vector Embedding Process

```mermaid
graph LR
    subgraph "Input Document"
        PDF[PDF Document]
    end

    subgraph "Parsing"
        Doc[Docling Parser]
        MD[Markdown Output]
    end

    subgraph "Chunking Strategy"
        Split[Text Splitter]
        C1[Chunk 1<br/>500 chars]
        C2[Chunk 2<br/>500 chars]
        C3[Chunk 3<br/>500 chars]
    end

    subgraph "Embedding Generation"
        Model[all-MiniLM-L6-v2<br/>Transformer Model]
        V1[Vector 1<br/>[0.23, -0.45, 0.67, ...<br/>384 dimensions]]
        V2[Vector 2<br/>[0.19, -0.52, 0.71, ...<br/>384 dimensions]]
        V3[Vector 3<br/>[0.31, -0.38, 0.59, ...<br/>384 dimensions]]
    end

    subgraph "Storage"
        DB[(Supabase<br/>pgvector)]
    end

    PDF --> Doc
    Doc --> MD
    MD --> Split
    Split --> C1
    Split --> C2
    Split --> C3

    C1 --> Model
    C2 --> Model
    C3 --> Model

    Model --> V1
    Model --> V2
    Model --> V3

    V1 --> DB
    V2 --> DB
    V3 --> DB

    classDef input fill:#FFE6E6,stroke:#CC0000
    classDef process fill:#E6F3FF,stroke:#0066CC
    classDef vector fill:#FFE6FF,stroke:#CC00CC
    classDef storage fill:#E6FFE6,stroke:#00CC00

    class PDF input
    class Doc,MD,Split,C1,C2,C3,Model process
    class V1,V2,V3 vector
    class DB storage
```

## 5. Database Schema Architecture

```mermaid
erDiagram
    KNOWLEDGE_BASE {
        uuid id PK
        text content
        jsonb metadata
        vector_384 embedding
        timestamptz created_at
    }

    KNOWLEDGE_BASE ||--o{ METADATA_FIELDS : contains

    METADATA_FIELDS {
        string source
        string notification_number
        int year
        string department
        int chunk_index
        int total_chunks
        string type
    }

    KNOWLEDGE_BASE ||--o{ IVFFLAT_INDEX : indexed_by

    IVFFLAT_INDEX {
        vector_384 embedding
        int lists
        string ops
    }
```

## 6. Component Block Diagram

```mermaid
graph TB
    subgraph "External World"
        Gov[Government Portals]
        Users[End Users]
    end

    subgraph "Data Collection Module"
        Playwright[Playwright Engine<br/>- Headless Browser<br/>- Download Manager<br/>- Anti-Bot Handling]
        PDFStore[Local PDF Cache<br/>- Raw Documents<br/>- Deduplication<br/>- Version Control]
    end

    subgraph "Processing Module"
        DoclingEngine[Docling Engine<br/>- Layout Analysis<br/>- Table Detection<br/>- OCR Support]

        TextProcessor[Text Processor<br/>- Chunking Logic<br/>- Overlap Management<br/>- Metadata Extraction]

        EmbedEngine[Embedding Engine<br/>- Model: all-MiniLM-L6-v2<br/>- Dimension: 384<br/>- Batch Processing]
    end

    subgraph "Storage Module"
        SupabaseDB[(Supabase PostgreSQL<br/>- pgvector Extension<br/>- IVFFLAT Index<br/>- Connection Pooler)]
    end

    subgraph "Query Module"
        SearchAPI[Search API<br/>- Vector Similarity<br/>- Hybrid Search<br/>- Result Ranking]

        LLMIntegration[LLM Integration<br/>- Context Injection<br/>- Prompt Engineering<br/>- Response Streaming]
    end

    Gov -->|HTTPS| Playwright
    Playwright -->|PDF Files| PDFStore
    PDFStore -->|Read| DoclingEngine
    DoclingEngine -->|Markdown| TextProcessor
    TextProcessor -->|Chunks| EmbedEngine
    EmbedEngine -->|Vectors + Metadata| SupabaseDB

    Users -->|Query| SearchAPI
    SearchAPI -->|Vector Search| SupabaseDB
    SupabaseDB -->|Relevant Docs| SearchAPI
    SearchAPI -->|Context| LLMIntegration
    LLMIntegration -->|Answer| Users

    classDef external fill:#FFE6E6,stroke:#CC0000,stroke-width:2px
    classDef collection fill:#E6F3FF,stroke:#0066CC,stroke-width:2px
    classDef processing fill:#FFF4E6,stroke:#FF9900,stroke-width:2px
    classDef storage fill:#E6FFE6,stroke:#00CC00,stroke-width:2px
    classDef query fill:#F0E6FF,stroke:#9900CC,stroke-width:2px

    class Gov,Users external
    class Playwright,PDFStore collection
    class DoclingEngine,TextProcessor,EmbedEngine processing
    class SupabaseDB storage
    class SearchAPI,LLMIntegration query
```

## 7. Deployment Architecture

```mermaid
graph TB
    subgraph "Development Environment"
        DevMachine[Developer Laptop<br/>- uv virtual env<br/>- Local testing]
    end

    subgraph "Scheduled Jobs Layer"
        CronJob[Cron/GitHub Actions<br/>- Daily scraping<br/>- Incremental updates]
    end

    subgraph "Processing Infrastructure"
        Worker1[Worker Instance 1<br/>- PDF Processing<br/>- Embedding Generation]
        Worker2[Worker Instance 2<br/>- Backup Worker<br/>- Load Balancing]
    end

    subgraph "Database Layer"
        Primary[(Supabase Primary<br/>- Write Operations<br/>- Vector Storage)]
        Replica[(Read Replica<br/>- Query Operations<br/>- Analytics)]
    end

    subgraph "API Layer"
        APIServer1[API Server 1<br/>- Search Endpoint<br/>- Load Balanced]
        APIServer2[API Server 2<br/>- Backup Server<br/>- Failover]
        LoadBalancer[Load Balancer<br/>- Traffic Distribution]
    end

    subgraph "Frontend Layer"
        WebApp[Web Application<br/>- React/Next.js<br/>- Real-time Chat]
        MobileApp[Mobile App<br/>- iOS/Android<br/>- Offline Support]
    end

    DevMachine -.->|Deploy| CronJob
    CronJob -->|Trigger| Worker1
    CronJob -->|Trigger| Worker2

    Worker1 -->|Write| Primary
    Worker2 -->|Write| Primary

    Primary -->|Replicate| Replica

    Replica -->|Read| APIServer1
    Replica -->|Read| APIServer2

    APIServer1 --> LoadBalancer
    APIServer2 --> LoadBalancer

    LoadBalancer --> WebApp
    LoadBalancer --> MobileApp

    classDef dev fill:#E6F3FF,stroke:#0066CC,stroke-width:2px
    classDef infra fill:#FFF4E6,stroke:#FF9900,stroke-width:2px
    classDef db fill:#E6FFE6,stroke:#00CC00,stroke-width:2px
    classDef api fill:#FFE6FF,stroke:#CC00CC,stroke-width:2px
    classDef frontend fill:#FFE6E6,stroke:#CC0000,stroke-width:2px

    class DevMachine dev
    class CronJob,Worker1,Worker2 infra
    class Primary,Replica db
    class APIServer1,APIServer2,LoadBalancer api
    class WebApp,MobileApp frontend
```

## 8. Error Handling & Retry Flow

```mermaid
stateDiagram-v2
    [*] --> StartScraping

    StartScraping --> NavigateToPortal
    NavigateToPortal --> WaitForTable

    WaitForTable --> TableLoaded: Success
    WaitForTable --> RetryNavigation: Timeout

    RetryNavigation --> NavigateToPortal: Attempt < 3
    RetryNavigation --> LogError: Attempt >= 3

    TableLoaded --> DownloadPDF

    DownloadPDF --> SaveToLocal: Success
    DownloadPDF --> RetryDownload: Failed

    RetryDownload --> DownloadPDF: Attempt < 3
    RetryDownload --> SkipFile: Attempt >= 3

    SaveToLocal --> ParsePDF

    ParsePDF --> GenerateEmbedding: Success
    ParsePDF --> RetryParse: Failed

    RetryParse --> ParsePDF: Attempt < 2
    RetryParse --> QuarantineFile: Attempt >= 2

    GenerateEmbedding --> InsertToDB

    InsertToDB --> NextFile: Success
    InsertToDB --> RetryInsert: Connection Error

    RetryInsert --> InsertToDB: Attempt < 5
    RetryInsert --> LogError: Attempt >= 5

    NextFile --> [*]: All Files Processed
    SkipFile --> NextFile
    QuarantineFile --> NextFile
    LogError --> [*]
```

## 9. Vector Similarity Search Algorithm

```mermaid
graph TD
    Start([User Query:<br/>'duty exemptions electronics'])

    Start --> Encode[Encode Query to Vector<br/>sentence-transformers]

    Encode --> QueryVec[Query Vector<br/>[0.23, -0.45, 0.67, ..., 0.12]]

    QueryVec --> Search[Execute SQL:<br/>ORDER BY embedding <=> query_vector]

    Search --> Index{Use IVFFLAT Index}

    Index --> Probe[Probe nearby clusters<br/>lists=100]

    Probe --> Calc[Calculate Cosine Distance<br/>1 - cosine_similarity]

    Calc --> Rank[Rank by Distance<br/>Lower = More Similar]

    Rank --> Filter[Apply Filters<br/>- Minimum similarity: 0.7<br/>- Department: DGFT]

    Filter --> TopK[Return Top K Results<br/>K = 5]

    TopK --> Result1[Result 1: Distance 0.12<br/>'Notification 45/2024...']
    TopK --> Result2[Result 2: Distance 0.18<br/>'Circular 12/2024...']
    TopK --> Result3[Result 3: Distance 0.23<br/>'Exemption List...']

    Result1 --> End([Return to API])
    Result2 --> End
    Result3 --> End

    classDef query fill:#E6F3FF,stroke:#0066CC,stroke-width:2px
    classDef process fill:#FFF4E6,stroke:#FF9900,stroke-width:2px
    classDef result fill:#E6FFE6,stroke:#00CC00,stroke-width:2px

    class Start,QueryVec query
    class Encode,Search,Index,Probe,Calc,Rank,Filter,TopK process
    class Result1,Result2,Result3,End result
```

## 10. Chunk Overlap Strategy

```mermaid
graph LR
    subgraph "Original Document"
        Doc[Full Document Text<br/>2000 characters]
    end

    subgraph "Chunking with Overlap"
        C1["Chunk 1<br/>Chars 0-500<br/>'Notification 45/2024...<br/>Electronics import duty...'"]

        O1["Overlap 1<br/>Chars 450-500<br/>'...duty exemption applies'"]

        C2["Chunk 2<br/>Chars 450-950<br/>'duty exemption applies...<br/>to components under...'"]

        O2["Overlap 2<br/>Chars 900-950<br/>'...under HS Code 8541'"]

        C3["Chunk 3<br/>Chars 900-1400<br/>'under HS Code 8541...<br/>subject to conditions...'"]
    end

    subgraph "Why Overlaps Matter"
        Benefit1[Preserves Context<br/>Across Boundaries]
        Benefit2[Prevents Information Loss<br/>at Split Points]
        Benefit3[Improves Retrieval<br/>Accuracy]
    end

    Doc --> C1
    C1 --> O1
    O1 --> C2
    C2 --> O2
    O2 --> C3

    O1 -.->|Prevents| Benefit1
    O2 -.->|Prevents| Benefit2
    C1 -.->|Improves| Benefit3

    classDef doc fill:#FFE6E6,stroke:#CC0000,stroke-width:2px
    classDef chunk fill:#E6F3FF,stroke:#0066CC,stroke-width:2px
    classDef overlap fill:#FFF4E6,stroke:#FF9900,stroke-width:2px
    classDef benefit fill:#E6FFE6,stroke:#00CC00,stroke-width:2px

    class Doc doc
    class C1,C2,C3 chunk
    class O1,O2 overlap
    class Benefit1,Benefit2,Benefit3 benefit
```

## 11. Performance Optimization Pipeline

```mermaid
graph TB
    subgraph "Optimization Stages"
        Raw[Raw PDF Processing<br/>⏱️ 5 min/PDF]

        Opt1[Stage 1: Batch Processing<br/>⏱️ 2 min/PDF<br/>✓ Process 10 PDFs in parallel]

        Opt2[Stage 2: Caching<br/>⏱️ 1 min/PDF<br/>✓ Cache parsed Markdown<br/>✓ Skip duplicate files]

        Opt3[Stage 3: Async I/O<br/>⏱️ 30 sec/PDF<br/>✓ Async DB writes<br/>✓ Connection pooling]

        Opt4[Stage 4: GPU Acceleration<br/>⏱️ 10 sec/PDF<br/>✓ Batch embeddings<br/>✓ GPU encoding]

        Final[Production Ready<br/>⏱️ 10 sec/PDF<br/>🎯 30x faster than baseline]
    end

    Raw --> Opt1
    Opt1 --> Opt2
    Opt2 --> Opt3
    Opt3 --> Opt4
    Opt4 --> Final

    classDef slow fill:#FFE6E6,stroke:#CC0000,stroke-width:2px
    classDef medium fill:#FFF4E6,stroke:#FF9900,stroke-width:2px
    classDef fast fill:#FFFDE6,stroke:#CCCC00,stroke-width:2px
    classDef fastest fill:#E6FFE6,stroke:#00CC00,stroke-width:2px

    class Raw slow
    class Opt1,Opt2 medium
    class Opt3 fast
    class Opt4,Final fastest
```

## 12. Monitoring & Observability

```mermaid
graph TB
    subgraph "Application Layer"
        Scraper[Scraper Process]
        Ingestor[Ingestion Process]
        API[Search API]
    end

    subgraph "Metrics Collection"
        Prometheus[Prometheus Metrics<br/>- Scrape duration<br/>- PDF count<br/>- Embedding time<br/>- Query latency]
    end

    subgraph "Logging"
        Logs[Centralized Logs<br/>- Error tracking<br/>- Audit trail<br/>- Performance logs]
    end

    subgraph "Alerting"
        Alert1[Alert: Scraping Failed<br/>→ Slack notification]
        Alert2[Alert: High Error Rate<br/>→ Email to team]
        Alert3[Alert: DB Connection Issues<br/>→ PagerDuty]
    end

    subgraph "Dashboards"
        Grafana[Grafana Dashboard<br/>- Ingestion rate<br/>- Storage usage<br/>- Query performance<br/>- Error trends]
    end

    Scraper -->|Metrics| Prometheus
    Ingestor -->|Metrics| Prometheus
    API -->|Metrics| Prometheus

    Scraper -->|Logs| Logs
    Ingestor -->|Logs| Logs
    API -->|Logs| Logs

    Prometheus -->|Visualize| Grafana
    Logs -->|Aggregate| Grafana

    Prometheus -->|Trigger| Alert1
    Logs -->|Trigger| Alert2
    Prometheus -->|Trigger| Alert3

    classDef app fill:#E6F3FF,stroke:#0066CC,stroke-width:2px
    classDef monitor fill:#FFF4E6,stroke:#FF9900,stroke-width:2px
    classDef alert fill:#FFE6E6,stroke:#CC0000,stroke-width:2px
    classDef viz fill:#E6FFE6,stroke:#00CC00,stroke-width:2px

    class Scraper,Ingestor,API app
    class Prometheus,Logs monitor
    class Alert1,Alert2,Alert3 alert
    class Grafana viz
```

---

These diagrams provide comprehensive visual understanding of:

1. **System Architecture** - Overall component relationships
2. **Sequence Flow** - Step-by-step process execution
3. **Query Mechanics** - How RAG retrieval works
4. **Vector Processing** - Embedding generation pipeline
5. **Database Design** - Schema and indexing strategy
6. **Component Blocks** - Detailed module breakdown
7. **Deployment** - Production infrastructure
8. **Error Handling** - Retry and failure management
9. **Search Algorithm** - Vector similarity mechanics
10. **Chunking Strategy** - Text splitting with overlap
11. **Optimization** - Performance improvement stages
12. **Monitoring** - Observability setup

You can copy any of these Mermaid diagrams directly into your blog post or documentation!