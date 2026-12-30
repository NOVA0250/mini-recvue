[Mini recvue layer 1 Technical Reference.pdf](https://github.com/user-attachments/files/37003505/Mini.recvue.layer.1.Technical.Reference.pdf)
[READMElayer1.md](https://github.com/user-attachments/files/37003524/READMElayer1.md)

# Mini Billing Platform (Layer 1) with ORM

A command line billing system built with Python, SQLAlchemy, Typer and PostgreSQL. It manages customers and products, turns confirmed orders into invoices and tracks payments.

> **Status:** not ready for production. See [Known issues](#known-issues).

## Contents

- [Quick start](#quick-start)
- [Commands](#commands)
- [Architecture](#architecture)
- [Workflow](#workflow)
- [Business rules](#business-rules)
- [Data model](#data-model)
- [Troubleshooting](#troubleshooting)
- [Known issues](#known-issues)
- [Roadmap](#roadmap)

## Quick start

**Requirements:** Python 3 and PostgreSQL. Tested with Python 3.13 and PostgreSQL 16.

```bash
python -m venv .venv
source .venv/bin/activate
pip install sqlalchemy "psycopg[binary]" typer rich python-dotenv
```

Create a `.env` file in the project root:

```env
DATABASE_URL=postgresql+psycopg://billing:billing_dev@localhost:5433/billing
```

If you need a local database, this Docker command matches the URL above:

```bash
docker run -d --name billing-db -p 5433:5432 \
  -e POSTGRES_USER=billing -e POSTGRES_PASSWORD=billing_dev -e POSTGRES_DB=billing \
  postgres:16
```

Create the tables. This is for development only, as it does not alter existing tables.

```bash
python -c "import billing.models
from billing.db import Base, engine
Base.metadata.create_all(engine)"
```

Run the demo on an empty database:

```bash
python -m billing seed
python -m billing order-confirm 1
python -m billing invoice-generate 1
python -m billing payment-record 1 3000 upi UTR1
python -m billing invoice-show 1
```

The invoice totals **7198.00 INR**, with **4198.00** outstanding after the payment.

## Commands

Prefix each with `python -m billing`.

| Command | Purpose |
|---|---|
| `customer-add NAME [--email] [--phone] [--address]` | Add a customer |
| `customer-list` | List customers |
| `product-add SKU NAME PRICE [--tax-rate 0.18] [--currency INR]` | Add a product |
| `product-list` | List products |
| `order-create CUSTOMER_ID [--currency INR]` | Open a draft order |
| `order-add-item ORDER_ID PRODUCT_ID QTY [--discount 0.00]` | Add a line. The discount applies to the whole line |
| `order-confirm ORDER_ID` | Freeze prices and confirm |
| `invoice-generate ORDER_ID` | Create the invoice, or return the existing one |
| `invoice-show INVOICE_ID` | Show totals, lines and balance |
| `payment-record INVOICE_ID AMOUNT METHOD REFERENCE` | Record a full or part payment |
| `seed` | Load demo data |

## Architecture

```mermaid
flowchart LR
    U[Operator] --> C[cli.py]
    C --> S[services.py]
    S --> R[repository.py]
    R --> DB[(PostgreSQL)]
    S --> M[models.py]
    R --> M
    C --> D[db.py]
    M --> D
```

| File | Responsibility |
|---|---|
| `billing/cli.py` | Parses input, owns the transaction, prints results |
| `billing/services.py` | Validation, state changes, money calculations |
| `billing/repository.py` | Database queries and inserts |
| `billing/models.py` | Tables, relationships, constraints |
| `billing/db.py` | Engine and session setup |
| `billing/__main__.py` | Entry point for `python -m billing` |
| `billing/__init__.py` | Package marker |

Write commands run inside `SessionLocal.begin()`, so each one commits fully or rolls back. Services never commit.

## Workflow

```mermaid
flowchart LR
    A[Customer and products] --> B[Draft order]
    B -->|add items| B
    B -->|confirm| C[Confirmed order]
    C -->|generate| D[Invoice]
    D -->|record| E[Payments]
```

## Business rules

- Money uses `Decimal`, rounded half up to two places.
- Tax is calculated per line, after discount.
- Name, SKU, price and tax rate are copied to the order line at **confirmation**, so later catalogue changes do not affect it.
- One order produces at most one invoice.
- A payment may not exceed the outstanding balance (see issue 1).
- Payment references are unique.
- Payment status (`UNPAID`, `PARTIALLY_PAID`, `PAID`) is calculated, not stored.

```text
gross       = unit_price x quantity
taxable     = gross - discount
tax         = round(taxable x tax_rate)
line_total  = taxable + tax
grand_total = sum(gross) - sum(discount) + sum(tax)
```

## Data model

```mermaid
erDiagram
    customers ||--o{ orders : places
    orders ||--o{ order_items : contains
    products ||--o{ order_items : "appears in"
    orders ||--o| invoices : "billed by"
    invoices ||--o{ invoice_items : contains
    invoices ||--o{ payments : receives
```

| Table | Holds | Key constraints | Remember |
|---|---|---|---|
| `customers` | Who is billed | Unique email | *People change; keep their row, flip the flag.* |
| `products` | Current price list | Unique SKU, price > 0, tax 0 to 1 | *The catalogue speaks of today only.* |
| `orders` | The request | Status `draft` or `confirmed` | *A draft is a wish; a confirmed order is a promise.* |
| `order_items` | Lines and snapshots | Quantity > 0, discount >= 0 | *Copy at the moment of promise.* |
| `invoices` | Financial header | Unique `order_id` and number | *One order, one bill, written once.* |
| `invoice_items` | Billed lines, stored as values | Belongs to an invoice | *The bill quotes; it does not look up.* |
| `payments` | Money received | Amount > 0, unique reference | *Balance is derived, never stored.* |

**Mnemonics**

- Table order: **Who, What, Wish, Lines, Bill, Bill lines, Money**.
- Snapshot columns: **Never Skip Price or Tax** (name, SKU, price, tax).

## Troubleshooting

| Error | Likely cause |
|---|---|
| Connection refused | PostgreSQL is stopped, or `DATABASE_URL` is wrong |
| `relation ... does not exist` | Tables have not been created |
| `Draft order not found` | Wrong ID, or the order is already confirmed |
| `Payment exceeds outstanding balance` | Check the balance with `invoice-show` |
| `UniqueViolation` | Duplicate email, SKU or payment reference |
| `StringDataRightTruncation` | A value is longer than its column |

## Known issues

| # | Severity | Issue | Suggested fix |
|---|---|---|---|
| 1 | Critical | Simultaneous payments can overpay an invoice | Lock the invoice row |
| 2 | High | Long name and SKU overflow the 200 character invoice description | Widen to 255 |
| 3 | High | A line added during confirmation has no snapshot, blocking invoicing | Lock the order row |
| 4 | High | An oversized discount leaves an order unconfirmable | Validate on add; allow line removal |
| 5 | Medium | Order currency is not validated | Check against a currency list |
| 6 | Medium | A repeated payment reference raises a database error | Return the original payment if details match |
| 7 | Medium | Email uniqueness is case sensitive | Lower-case on input |
| 8 | Low | A zero-value invoice shows `UNPAID` | Treat zero balance as paid |
| 9 | Low | Business errors print a traceback | Handle `ValueError` in the CLI |

<details>
<summary>Fix for issues 1 and 3</summary>

```python
# repository.py
def lock_invoice(session: Session, invoice_id: int) -> Invoice | None:
    return session.get(Invoice, invoice_id, with_for_update=True)


def lock_order(session: Session, order_id: int) -> Order | None:
    return session.get(Order, order_id, with_for_update=True)
```

In `services.py`, use `lock_invoice` in `record_payment`, and `lock_order` in `add_order_item` and `confirm_order`.

</details>

## Roadmap

- [ ] Fix issues 1 to 4
- [ ] Add a dependency file, migrations (for example Alembic) and tests
- [ ] Remove the default database password from `db.py`
- [ ] Add authentication, audit logging and foreign key indexes
- [ ] Add order cancellation, credit notes and refunds
- [ ] Review GST invoice requirements, including consecutive numbering, if used in India
