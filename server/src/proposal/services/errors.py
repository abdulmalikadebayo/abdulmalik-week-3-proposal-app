class ServiceError(Exception):
    """A problem to explain to the user. `message` is always safe to show."""

    status = 400

    def __init__(self, message: str, reference: str = "", **data):
        super().__init__(message)
        self.message = message
        self.reference = reference
        self.data = data


class MaterialError(ServiceError):
    pass


class DraftingError(ServiceError):
    status = 502


class WorkflowError(ServiceError):
    status = 409


class ProposalReplaced(ServiceError):
    status = 410


class JobRunning(WorkflowError):
    pass


class VersionConflict(WorkflowError):
    pass
