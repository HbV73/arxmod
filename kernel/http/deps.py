from fastapi import Request

from kernel.persistence.ports import Store


def get_store(request: Request) -> Store:
    return request.app.state.store
