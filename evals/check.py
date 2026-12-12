"""Small assertion helpers shared by the eval cases."""


def raises(exc, fn, *args, **kwargs):
    """Assert fn(*args, **kwargs) raises exc; return the exception."""
    try:
        fn(*args, **kwargs)
    except exc as e:
        return e
    raise AssertionError(f"{getattr(fn, '__name__', fn)} should raise {exc.__name__}")


def sign_off(t, wf, by="Facilitator"):
    """The two-step sign-off a facilitator does at the end of a session."""
    s = t.request_signoff(wf)
    t.approve_working_file(wf, s["token"], by)
    return s


def statuses(t, wf):
    return {c["id"]: c["status"] for c in t.change_log(wf)}
