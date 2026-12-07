from src.domain.model import Order


def show(order: Order) -> str:
    return order.name
