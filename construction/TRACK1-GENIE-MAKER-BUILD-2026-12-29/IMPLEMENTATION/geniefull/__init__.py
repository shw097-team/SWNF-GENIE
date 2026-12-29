"""geniefull — Track1 full-form GENIE/MAKER implementation (TEST_ENV_ONLY).

Built under TRACK1-GENIE-MAKER-BUILD-2026-12-29. Read-only consumption of
Gen1 / Track2 / Track3 inputs; all writes stay inside this ticket directory.
"""

__version__ = "1.0.0-track1-full-2026-12-29"
CLAIM_CEILING = "TEST_ENV_ONLY"

from . import common, pave, ioel, came, spfr, lafe, maker, l1l2l3, fabric, governance, s3, gbrain  # noqa: F401
