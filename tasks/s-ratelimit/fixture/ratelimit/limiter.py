class Limiter:
    def __init__(self, rate: float, capacity: int):
        raise NotImplementedError

    def allow(self, key: str, now: float, cost: int = 1) -> bool:
        raise NotImplementedError

    def retry_after(self, key: str, now: float, cost: int = 1) -> float:
        raise NotImplementedError

    def prune(self, now: float) -> int:
        raise NotImplementedError
