class SlotNotFoundError(LookupError):
    def __init__(self, slot_no: int) -> None:
        self.slot_no = slot_no
        super().__init__(f"Slot {slot_no} not found")


class CommandDispatchError(RuntimeError):
    pass


class InvalidWebhookSecretError(PermissionError):
    pass
