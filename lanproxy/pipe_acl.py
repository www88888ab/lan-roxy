"""Named pipe ACL so LocalSystem service accepts GUI/CLI clients."""

from __future__ import annotations


def pipe_security_attributes():
    """Return SECURITY_ATTRIBUTES allowing normal users to use the service pipe."""
    import ntsecuritycon as con
    import pywintypes
    import win32security

    sd = win32security.SECURITY_DESCRIPTOR()
    acl = win32security.ACL()
    access = con.FILE_GENERIC_READ | con.FILE_GENERIC_WRITE
    for sid_text in (
        "S-1-5-18",  # SYSTEM
        "S-1-5-11",  # Authenticated Users
        "S-1-1-0",  # Everyone (covers all local logon sessions)
    ):
        sid = win32security.ConvertStringSidToSid(sid_text)
        acl.AddAccessAllowedAce(win32security.ACL_REVISION, access, sid)
    sd.SetSecurityDescriptorDacl(1, acl, 0)

    sa = pywintypes.SECURITY_ATTRIBUTES()
    sa.bInheritHandle = False
    sa.SECURITY_DESCRIPTOR = sd
    return sa
