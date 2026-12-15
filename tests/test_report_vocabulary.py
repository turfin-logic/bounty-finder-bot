"""
Report vocabulary tests.

Issue #4 reported a WEB2 finding — a .ts file on a HackerOne program — and the
generator produced:

    **Affected Contract:** `packages/better-auth/src/test-utils/test-instance.ts`
    ## 💰 Payout Wallet Information (Phantom)
    - **Payout Address:** ``
    ```solidity
    ...
    an attacker or standard protocol user can trigger unexpected reverts or state
    desynchronization.
    ...
    - **Funds at Risk:** Up to maximum protocol pool value.

Solity fences around TypeScript. A Phantom (Solana) wallet for an Ethereum/EVM
default. "Reverts" and "state desynchronization" for a database query. And an
EMPTY payout address emitted as two backticks, which is the one field a reviewer
needs and it is blank.

These tests are written first, on purpose. Issue #5 asks for red before the fix
and green after, so the red has to actually be observed.

Run:  python -m pytest tests/test_report_vocabulary.py -v
"""

import os
import unittest
from pathlib import Path

from core import report_generator as rg_mod
from core.report_generator import ReportGenerator


def generate(target, details):
    """Generate a report into a temp dir and return its text."""
    import tempfile
    gen = ReportGenerator()
    with tempfile.TemporaryDirectory() as td:
        gen.output_dir = Path(td)
        path = gen.generate(target, details)
        return Path(path).read_text(encoding="utf-8")


WEB2_TARGET = {
    "name": "Vercel",
    "platform": "HackerOne (Web2 Bug Bounty)",
    "url": "https://hackerone.com/vercel",
    "payout_wallet": {"network": "USD / Platform Escrow", "address": ""},
}
WEB2_DETAILS = {
    "title": "WEB-04 - Potential SQL String Interpolation",
    "severity": "HIGH",
    "contract": "packages/better-auth/src/test-utils/test-instance.ts",
    "line": 119,
    "description": "Formatted/template SQL queries can allow SQL injection when user input is interpolated.",
    "snippet": "await pool.query(`CREATE SCHEMA IF NOT EXISTS ${quotePostgresIdentifier(postgresSchema)}`);",
    "poc": "",
    "mitigation": "Use parameterized / prepared statements exclusively.",
}
WEB3_TARGET = {
    "name": "Wormhole",
    "platform": "Immunefi",
    "url": "https://immunefi.com/bug-bounty/wormhole/",
    "payout_wallet": {"network": "Ethereum / EVM", "address": "0xabc"},
}
WEB3_DETAILS = dict(WEB2_DETAILS, contract="contracts/Wormhole.sol")


class TestWeb2Vocabulary(unittest.TestCase):
    """A Web2 target must not be described in Web3 words."""

    def test_web2_does_not_say_affected_contract(self):
        out = generate(WEB2_TARGET, WEB2_DETAILS)
        self.assertNotIn("Affected Contract", out,
                         "a .ts file is not a contract")

    def test_web2_does_not_name_a_phantom_wallet(self):
        out = generate(WEB2_TARGET, WEB2_DETAILS)
        self.assertNotIn("(Phantom)", out,
                         "Phantom is a Solana wallet; the default network is EVM")

    def test_web2_does_not_fence_as_solidity(self):
        out = generate(WEB2_TARGET, WEB2_DETAILS)
        self.assertNotIn("```solidity", out,
                         "TypeScript fenced as solidity")

    def test_web2_fence_uses_the_real_language(self):
        out = generate(WEB2_TARGET, WEB2_DETAILS)
        self.assertIn("```typescript", out,
                      "the snippet is TypeScript and must be fenced as such")

    def test_web3_still_says_contract_and_solidity(self):
        """The control. A fix that breaks Web3 has not fixed anything."""
        out = generate(WEB3_TARGET, WEB3_DETAILS)
        self.assertIn("Affected Contract", out)
        self.assertIn("```solidity", out)


class TestPayoutAddress(unittest.TestCase):
    """The payout address is the field a reviewer reads first. It must never be
    silently empty."""

    def test_empty_address_is_stated_not_blanked(self):
        out = generate(WEB2_TARGET, WEB2_DETAILS)
        self.assertNotIn("**Payout Address:** ``", out,
                         "empty backticks are not a value")
        low = out.lower()
        self.assertTrue("not set" in low or "unset" in low or "unspecified" in low,
                        "an empty payout must be named as empty, with a reason")

    def test_set_address_is_shown(self):
        out = generate(WEB3_TARGET, WEB3_DETAILS)
        self.assertIn("0xabc", out)


class TestEmptyPoc(unittest.TestCase):
    """A PoC section containing only a placeholder comment is not a PoC."""

    def test_empty_poc_is_marked_not_placeholdered(self):
        out = generate(WEB2_TARGET, WEB2_DETAILS)
        self.assertNotIn("// Proof of Concept code here", out,
                         "the default placeholder was published as though it were content")


if __name__ == "__main__":
    unittest.main()