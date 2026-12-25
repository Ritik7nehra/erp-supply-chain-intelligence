# Process flows

The diagrams use Mermaid, which renders on GitHub and in Confluence (with the Mermaid macro).

## 1. Migration, end to end

```mermaid
flowchart LR
    A[Legacy extract] --> B[Profile and check]
    B --> C{Rules pass?}
    C -- reject --> D[Reject list]
    C -- pass or warn --> E[Map to SAP-style tables]
    D --> F[Cleansing rules]
    F --> G[Data steward corrections]
    G --> B
    E --> H[Reconcile rows and totals]
    H --> I{Go / no-go}
    I -- go --> J[Load and hypercare]
    I -- no-go --> F
```

## 2. Procure to pay, with EDI

```mermaid
sequenceDiagram
    participant P as Procurement (ERP)
    participant V as Vendor
    participant W as Warehouse
    participant F as Accounts payable
    P->>V: 850 Purchase order
    V->>W: 856 Advance ship notice
    W->>P: Goods receipt
    V->>F: 810 Invoice
    F->>F: Three-way match (850, 856, 810)
    alt quantities and prices agree
        F->>V: Payment
    else mismatch
        F->>P: Exception for review
    end
```

## 3. Plan to produce (where bad data hurts)

```mermaid
flowchart TD
    D[Demand] --> M[Material requirements planning]
    BOM[(BOMs)] --> M
    STK[(Stock)] --> M
    MM[(Material master: cost, lead time, safety stock)] --> M
    M --> PO[Purchase orders]
    M --> WO[Work orders]
    PO --> R[Receipts] --> STK
    WO --> FG[Finished goods] --> STK
    STK --> S[Sales order fulfilment]
```

| Bad data | Effect on this flow |
|---|---|
| Duplicate material | Stock and demand split across two numbers, so planning over-orders |
| Broken or missing BOM link | Component not planned, so production stops |
| Wrong BOM quantity | Too much or too little of a component ordered |
| Negative or inflated stock | Planning thinks it has stock it does not have, or orders nothing |
| Wrong cost | Inventory value and margins are misstated |

## 4. Order to cash

```mermaid
flowchart LR
    C[Customer order] --> ATP{Stock available?}
    ATP -- yes --> SH[Ship] --> INV[Invoice] --> CASH[Payment]
    ATP -- no --> BO[Backorder] --> PL[Plan supply] --> SH
```

## 5. System data flow

```mermaid
flowchart LR
    AW[AdventureWorks CSV] --> L[(legacy.duckdb)]
    L --> DQ[Rules and mock loads] --> T[(target.duckdb: SAP-style)]
    M5[M5 CSV] --> WH[(warehouse.duckdb)]
    T --> WH
    L --> WH
    WH --> DBT[dbt models and tests]
    DBT --> ML[Forecast, price, allocation]
    DBT --> EDI[EDI documents]
    ML --> BI[Dashboards and Power BI pack]
    DBT --> BI
    DQ --> GOV[Inventory and scorecard]
```
