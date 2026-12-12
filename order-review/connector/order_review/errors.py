"""Errors the connector raises when a call would break a business rule."""


class OrderReviewError(Exception):
    """Base class. The message is written for the facilitator to read."""


class RuleViolation(OrderReviewError):
    """A proposed change breaks R4 to R8 or R10 (off-list item, guessed quantity, ...)."""


class ApprovalError(OrderReviewError):
    """A step needs facilitator approval that has not been given (R9, R12)."""
