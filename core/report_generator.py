"""
Report Generator
Builds submission-ready bug disclosure reports.

WHY THIS FILE CHANGED
---------------------
Issue #4 reported a WEB2 finding: `test-instance.ts`, line 119, on a HackerOne
program. Issue #5 asked for the behaviour to be fixed. The generator answered a
Solidity question to a TypeScript target:

    **Affected Contract:** `packages/better-auth/src/test-utils/test-instance.ts`
    ## 💰 Payout Wallet Information (Phantom)      <- Phantom is a Solana wallet;
    - **Payout Address:** ``                        <- the default is EVM, and the
                                                       address is EMPTY
    ```solidity                                     <- TypeScript, fenced as Solity
    an attacker ... can trigger unexpected reverts or state desynchronization
    - **Funds at Risk:** Up to maximum protocol pool value.

So `generate()` now CLASSIFIES the target first, from the platform AND the file
extension, and picks its vocabulary from that. The extension wins over the
platform, because a .ts file is not a contract however the codebase was written.

The Web3 output is deliberately unchanged -- tests/test_report_vocabulary.py has
a control test asserting it, so a fix that breaks Web3 has not fixed anything.
"""
import os
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import REPORTS_DIR, WALLETS
from core.security import fence_untrusted, redact_secrets, safe_slug, scrub_untrusted_text

# Platforms whose findings are not smart contracts.
_WEB2_PLATFORMS = ("hackerone", "web2", "bugcrowd", "integrity", "yeswehack")

# Fence language by extension. Without this every snippet is fenced as solidity.
_LANG_BY_EXT = {
    ".sol": "solidity", ".ts": "typescript", ".tsx": "tsx", ".js": "javascript",
    ".jsx": "jsx", ".py": "python", ".go": "go", ".rs": "rust", ".java": "java",
    ".rb": "ruby", ".php": "php", ".cs": "csharp", ".c": "c", ".cpp": "cpp",
    ".sql": "sql", ".sh": "bash", ".yml": "yaml", ".yaml": "yaml", ".json": "json",
}

# Words that only make sense on a chain. Used to keep the Web2 report honest.
_WEB3_IMPACT = "Loss of funds or protocol denial of service."
_WEB2_IMPACT = "Unauthorised data access or query-level denial of service."


def classify(target, contract):
    """Return ("web3"|"web2", fence_language).

    THE EXTENSION WINS. A .ts file on HackerOne is not a Solidity contract, and
    letting the platform string decide would leave TypeScript fenced as Solity
    whenever the platform text was missing or ambiguous.
    """
    ext = os.path.splitext(str(contract or "").strip())[1].lower()
    plat = str(target.get("platform") or "").lower()
    if ext and ext != ".sol":
        return "web2", _LANG_BY_EXT.get(ext, ext.lstrip(".") or "text")
    if ext == ".sol":
        return "web3", "solidity"
    if any(k in plat for k in _WEB2_PLATFORMS):
        return "web2", "text"
    return "web3", "solidity"


class ReportGenerator:
    def __init__(self):
        self.output_dir = REPORTS_DIR

    def generate(self, target, finding_details):
        """Generate a markdown vulnerability report ready for submission."""
        title = scrub_untrusted_text(finding_details.get("title", "High-Severity Vulnerability Finding")).strip()
        severity = scrub_untrusted_text(finding_details.get("severity", "HIGH")).strip()
        contract = scrub_untrusted_text(finding_details.get("contract", "TargetContract.sol")).strip()
        line = finding_details.get("line", "TBD")
        description = scrub_untrusted_text(finding_details.get("description", "Vulnerability analysis...")).strip()

        kind, lang = classify(target, contract)
        web2 = kind == "web2"

        impact = scrub_untrusted_text(
            finding_details.get("impact", _WEB2_IMPACT if web2 else _WEB3_IMPACT)).strip()
        poc = redact_secrets(scrub_untrusted_text(finding_details.get("poc", ""))).strip()
        mitigation = scrub_untrusted_text(
            finding_details.get("mitigation", "Validate untrusted input before use.")).strip()
        snippet = redact_secrets(scrub_untrusted_text(finding_details.get("snippet", ""))).strip()
        fenced_snippet = fence_untrusted(snippet, source_url=target.get("url") or contract,
                                         max_chars=2500)

        # ---- vocabulary chosen by kind, not assumed ------------------------
        subject_label = "Affected File" if web2 else "Affected Contract"
        wallet = target.get("payout_wallet") or {}
        network = wallet.get("network") or ("USD / Platform Escrow" if web2 else "Ethereum / EVM")
        address = (wallet.get("address") or "").strip()
        if not address:
            for key in ("ETH", "BTC", "SOL"):
                if (WALLETS.get(key) or "").strip():
                    address = WALLETS[key].strip()
                    break
        # An empty address is the one field a reviewer reads first. Two backticks
        # is not a value, so say that it is unset and why.
        address_line = address if address else (
            "_not set_ — no payout address supplied. Set PAYOUT_ETH_ADDRESS / "
            "PAYOUT_BTC_ADDRESS / PAYOUT_SOL_ADDRESS, or target.payout_wallet.address.")

        # A PoC that is only the placeholder comment is not a proof of concept.
        if not poc or poc.startswith("//"):
            poc_block = "_No proof of concept written yet — the candidate is a static "
            poc_block += "\nsurface finding and has not been reproduced against a running instance._"
            poc_lang = lang
        else:
            poc_block = poc
            poc_lang = lang

        consequence = (
            "When this condition occurs, an untrusted request can reach the query "
            "with unescaped input." if web2 else
            "When this condition occurs under specific market/call states, an "
            "attacker or standard protocol user can trigger unexpected reverts or "
            "state desynchronization."
        )
        risk_label = "**Exposure:**" if web2 else "**Funds at Risk:**"
        risk_value = ("Up to the full data set reachable by the injected expression."
                      if web2 else "Up to maximum protocol pool value.")

        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        slug = safe_slug(target.get("name", "target"))
        sev_slug = safe_slug(severity, fallback="info")
        filename = f"{slug}_{sev_slug}_report.md"
        filepath = self.output_dir / filename

        content = f"""# Bug Bounty Vulnerability Submission: {title}

**Target Protocol:** {target.get('name')}  
**Platform:** {target.get('platform', 'Cantina / Immunefi')}  
**Target URL:** {target.get('url')}  
**Severity:** [{severity}]  
**{subject_label}:** `{contract}` (Line: {line})  
**Submission Date:** {timestamp}  

---

## 💰 Payout Wallet ({network})
- **Payout Address:** {address_line}

---

## 1. Vulnerability Summary
{description}

---

## 2. Vulnerability Details & Root Cause
In `{contract}`, the {('code path' if web2 else 'function logic')} fails to handle the required {('escaping' if web2 else 'security')} invariants.
Specifically:
```{lang}
// Vulnerable snippet reference (untrusted repo source fenced below)
{fenced_snippet}
```

{consequence}

---

## 3. Impact Analysis
**Estimated Severity:** **{severity}**  
**Direct Impact:**  
{impact}

- {risk_label} {risk_value}
- **Attack Feasibility:** Deterministic execution without special permissions.

---

## 4. Proof of Concept (PoC)
```{poc_lang}
{poc_block}
```

---

## 5. Recommended Mitigation
{mitigation}

---
*Report generated automatically by BountyFinder Bot.*
"""
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        return filepath