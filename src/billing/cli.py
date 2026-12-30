
import argparse
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .db import SessionLocal, init_db
from .models import Customer, Product, SalesOrder, OrderItem


def add_customer(args):
    try:
        with SessionLocal() as session:
            customer = Customer(
                name=args.name,
                email=args.email,
                phone=args.phone
            )
            session.add(customer)
            session.commit()
            session.refresh(customer)

            print(f"Customer created: ID={customer.id}")

    except IntegrityError:
        session.rollback()
        print("Error: Customer email already exists.")
    except Exception:
        session.rollback()
        raise


def list_customers(args):
    with SessionLocal() as session:
        customers = session.scalars(
            select(Customer).order_by(Customer.id)
        ).all()

        for c in customers:
            print(f"{c.id} | {c.name} | {c.email} | {c.phone}")


def add_product(args):
    try:
        price = Decimal(args.price)

        if not price.is_finite() or price < 0:
            raise ValueError("Price must be a finite non-negative number.")

        with SessionLocal() as session:
            product = Product(
                sku=args.sku,
                name=args.name,
                unit_price=price,
                description=args.description
            )
            session.add(product)
            session.commit()
            session.refresh(product)

            print(f"Product created: ID={product.id}")

    except InvalidOperation:
        print("Error: Invalid price.")
    except ValueError as e:
        print(f"Error: {e}")
    except IntegrityError:
        session.rollback()
        print("Error: Product SKU already exists.")


def list_products(args):
    with SessionLocal() as session:
        products = session.scalars(
            select(Product).order_by(Product.id)
        ).all()

        for p in products:
            print(
                f"{p.id} | {p.sku} | {p.name} | "
                f"INR {p.unit_price}"
            )

def create_order(args):
    try:
        parsed_items = []
        seen = set()

        for value in args.item:
            try:
                product_id, quantity = map(int, value.split(":"))
            except ValueError:
                raise ValueError(f"Invalid item format: {value}. Use ID:QUANTITY")

            if product_id <= 0 or quantity <= 0:
                raise ValueError("IDs and quantities must be positive.")

            if product_id in seen:
                raise ValueError(f"Duplicate product ID: {product_id}")

            seen.add(product_id)
            parsed_items.append((product_id, quantity))

        with SessionLocal() as session:
            customer = session.get(Customer, args.customer_id)

            if not customer:
                raise ValueError("Customer not found.")

            order = SalesOrder(
                order_number=args.number,
                customer=customer,
                status="draft"
            )

            session.add(order)
            session.flush()

            for product_id, quantity in parsed_items:
                product = session.get(Product, product_id)

                if not product or not product.is_active:
                    raise ValueError(
                        f"Product {product_id} missing or inactive."
                    )

                order.items.append(
                    OrderItem(
                        product=product,
                        product_name=product.name,
                        quantity=quantity,
                        unit_price=product.unit_price
                    )
                )

            session.commit()

            print(f"Order created: {order.order_number}")
            print(f"Order ID: {order.id}")

    except ValueError as e:
        print(f"Error: {e}")
    except IntegrityError:
        print("Error: Duplicate order number or database constraint violation.")


def list_orders(args):
    with SessionLocal() as session:
        orders = session.scalars(
            select(SalesOrder).order_by(SalesOrder.id)
        ).all()

        for order in orders:
            print(
                f"\n{order.order_number} | "
                f"Customer: {order.customer.name} | "
                f"Status: {order.status}"
            )

            for item in order.items:
                line_total = item.quantity * item.unit_price

                print(
                    f"  {item.product_name} | "
                    f"{item.quantity} x {item.unit_price} = {line_total}"
                )



def main():
    parser = argparse.ArgumentParser(
        description="Mini Billing Platform CLI"
    )

    sub = parser.add_subparsers(dest="entity", required=True)

    # DATABASE
    sub.add_parser("init").set_defaults(func=lambda args: init_db())

    # CUSTOMER
    customer = sub.add_parser("customer")
    customer_sub = customer.add_subparsers(dest="action", required=True)

    add_c = customer_sub.add_parser("add")
    add_c.add_argument("--name", required=True)
    add_c.add_argument("--email", required=True)
    add_c.add_argument("--phone")
    add_c.set_defaults(func=add_customer)

    list_c = customer_sub.add_parser("list")
    list_c.set_defaults(func=list_customers)

    # PRODUCT
    product = sub.add_parser("product")
    product_sub = product.add_subparsers(dest="action", required=True)

    add_p = product_sub.add_parser("add")
    add_p.add_argument("--sku", required=True)
    add_p.add_argument("--name", required=True)
    add_p.add_argument("--price", required=True)
    add_p.add_argument("--description")
    add_p.set_defaults(func=add_product)

    list_p = product_sub.add_parser("list")
    list_p.set_defaults(func=list_products)
        # ORDER
    order = sub.add_parser("order")
    order_sub = order.add_subparsers(
        dest="action", required=True
    )

    create_o = order_sub.add_parser("create")
    create_o.add_argument("--customer-id", type=int, required=True)
    create_o.add_argument("--number", required=True)
    create_o.add_argument(
        "--item",
        action="append",
        required=True,
        help="Product ID:Quantity. Repeat for multiple products."
    )
    create_o.set_defaults(func=create_order)

    list_o = order_sub.add_parser("list")
    list_o.set_defaults(func=list_orders)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
