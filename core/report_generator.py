"""
Report Generator
Builds submission-ready bug disclosure reports including impact,
affected lines, PoC template, and the user's Phantom payout wallet.
"""
import sys
import os
from pathlib import Path
from datetime import datetime, timezone

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import REPORTS_DIR, WALLETS
from core.security import fence_untrusted, redact_secrets, safe_slug, scrub_untrusted_text

class ReportGenerator:
    def __init__(self):
        self.output_dir = REPORTS_DIR

    def generate(self, target, finding_details):
        """
        Generates markdown vulnerability report ready for submission.
        Automatically chooses Web2 HTTP/endpoint or Web3 Solidity sections.
        """
        title = scrub_untrusted_text(finding_details.get("title", "High-Severity Vulnerability Finding")).strip()
        severity = scrub_untrusted_text(finding_details.get("severity", "HIGH")).strip()
        contract = scrub_untrusted_text(finding_details.get("contract", "TargetContract.sol")).strip()
        line = finding_details.get("line", "TBD")
        description = scrub_untrusted_text(finding_details.get("description", "Vulnerability analysis...")).strip()
        impact = scrub_untrusted_text(finding_details.get("impact", "Security boundary exposure requiring manual verification.")).strip()
        is_web2 = (
            finding_details.get("domain") == "web2"
            or target.get("kind") == "Web2 Bug Bounty"
            or title.upper().startswith("WEB2-")
        )
        default_poc = (
            "# Replace with verified HTTP request / reproduction steps after manual scope check\n"
            f"curl -i -sS -H 'Origin: https://example.invalid' '{finding_details.get('target_endpoint') or target.get('url')}'"
            if is_web2
            else "// Proof of Concept code here"
        )
        poc = redact_secrets(scrub_untrusted_text(finding_details.get("poc", default_poc)))
        mitigation = scrub_untrusted_text(finding_details.get("mitigation", "Ensure validation before execution.")).strip()
        snippet = redact_secrets(scrub_untrusted_text(finding_details.get("snippet", "// Refer to source evidence")))
        fenced_snippet = fence_untrusted(snippet, source_url=target.get("url") or contract, max_chars=2500)

        # Payout wallet assignment (Web3 targets only unless explicitly provided)
        wallet_info = target.get("payout_wallet") or (None if is_web2 else {"network": "Ethereum / EVM", "address": WALLETS["ETH"]})

        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        slug = safe_slug(target.get("name", "target"))
        sev_slug = safe_slug(severity, fallback="info")
        filename = f"{slug}_{sev_slug}_report.md"
        filepath = self.output_dir / filename

        asset_label = "Affected Endpoint / Host" if is_web2 else "Affected Contract"
        evidence_lang = "text" if is_web2 else "solidity"
        poc_lang = "bash" if is_web2 else "solidity"
        root_cause_note = (
            f"Probe evidence on `{contract}` indicates a candidate Web2 configuration or exposure that requires manual reproduction."
            if is_web2
            else (
                f"In `{contract}`, the function logic fails to handle the required security invariants.\n"
                "When this condition occurs under specific market/call states, an attacker or standard protocol user can trigger unexpected reverts or state desynchronization."
            )
        )
        impact_bullets = (
            "- **Verification Status:** Automated surface signal — confirm manual exploitability and program scope before reporting.\n"
            "- **Scope Check:** Validate exact hostname and vulnerability class against program policy."
            if is_web2
            else (
                "- **Funds at Risk:** Up to maximum protocol pool value.\n"
                "- **Attack Feasibility:** Deterministic execution without special permissions."
            )
        )
        wallet_section = ""
        if wallet_info and wallet_info.get("address"):
            wallet_section = (
                "\n---\n\n"
                "## 💰 Payout Wallet Information (Phantom)\n"
                f"- **Designated Network:** {wallet_info.get('network')}\n"
                f"- **Payout Address:** `{wallet_info.get('address')}`\n"
            )

        content = f"""# Bug Bounty Vulnerability Submission: {title}

**Target Program:** {target.get('name')}  
**Platform:** {target.get('platform', 'Cantina / Immunefi')}  
**Target URL:** {target.get('url')}  
**Severity:** [{severity}]  
**{asset_label}:** `{contract}` (Line: {line})  
**Submission Date:** {timestamp}  
{wallet_section}
---

## 1. Vulnerability Summary
{description}

---

## 2. Vulnerability Details & Evidence
```{evidence_lang}
{fenced_snippet}
```

{root_cause_note}

---

## 3. Impact Analysis
**Estimated Severity:** **{severity}**  
**Direct Impact:**  
{impact}

{impact_bullets}

---

## 4. Proof of Concept (PoC)
```{poc_lang}
{poc}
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
