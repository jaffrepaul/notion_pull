"""Analyze Notion call data and generate CSV reports."""

import json
import csv
import re
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime

DATA_DIR = Path(__file__).parent / "data"
RAW_DATA = DATA_DIR / "raw" / "all_pages.json"
CALLS_CSV = DATA_DIR / "analysis_calls.csv"
TOTALS_CSV = DATA_DIR / "analysis_totals.csv"


def extract_plain_text(blocks):
    """Extract plain text from Notion blocks."""
    texts = []
    for block in blocks:
        block_type = block.get("type")
        if block_type and block_type in block:
            rich_text = block[block_type].get("rich_text", [])
            for rt in rich_text:
                texts.append(rt.get("plain_text", ""))
    return "\n".join(texts)


def classify_call_intent(content, properties):
    """Classify the call intent based on content."""
    content_lower = content.lower()

    # Check for no-show
    if "no-show" in content_lower or "no show" in content_lower:
        return "No-show"

    # Check for cancelled
    if "cancelled" in content_lower or "canceled" in content_lower:
        return "Cancelled"

    # Check for real needs - specific technical issues or implementation help
    real_needs_keywords = [
        "helped", "set up", "setup", "configured", "fixed", "resolved",
        "struggling", "issue", "problem", "error", "bug", "debug",
        "source maps", "sourcemaps", "tracing", "spans", "distributed",
        "sdk", "config", "configuration", "implemented", "implementation",
        "migration", "migrating", "switching", "alerts", "logging",
        "session replay", "performance", "profiling", "n+1", "queries"
    ]

    if any(kw in content_lower for kw in real_needs_keywords):
        return "Real Needs"

    # Check for general/exploratory
    general_keywords = [
        "overview", "demo", "walkthrough", "explained", "introduction",
        "getting started", "general", "exploratory", "learning"
    ]

    if any(kw in content_lower for kw in general_keywords):
        return "General"

    # If there's substantial content, likely real needs
    if len(content) > 100:
        return "Real Needs"

    return "General"


def extract_tech_stack(content):
    """Extract tech stack/frameworks from content."""
    frameworks = []
    content_lower = content.lower()

    framework_patterns = {
        "Next.js": [r"next\.?js", r"nextjs"],
        "React": [r"\breact\b", r"react native" if "native" not in content_lower else None],
        "React Native": [r"react native"],
        "FastAPI": [r"fastapi", r"fast api"],
        "Django": [r"django"],
        "Flask": [r"flask"],
        "Express": [r"express"],
        "Vue": [r"vue\.?js", r"\bvue\b"],
        "Angular": [r"angular"],
        "SvelteKit": [r"sveltekit", r"svelte"],
        "Flutter": [r"flutter"],
        "Kotlin Multiplatform": [r"kotlin multiplatform", r"kotlin kmp", r"kmp"],
        "WordPress": [r"wordpress", r"word press"],
        "Java Spring Boot": [r"spring boot", r"java spring"],
        "Python": [r"\bpython\b"],
        "Celery": [r"celery"],
        "Supabase": [r"supabase"],
        "Deno": [r"\bdeno\b"],
        "Cloudflare Workers": [r"cloudflare worker", r"cf worker"],
        "Drizzle ORM": [r"drizzle"],
        "MAUI": [r"\bmaui\b"],
        "Astro": [r"\bastro\b"],
        "Remix": [r"\bremix\b"],
        "Create React App": [r"create react app", r"\bcra\b"],
        "Vite": [r"\bvite\b"],
        "PHP": [r"\bphp\b"],
        "Ruby": [r"\bruby\b", r"rails"],
        "Nginx": [r"nginx"],
        "Pydantic AI": [r"pydantic ai"],
        "Bolt": [r"\bbolt\b"],
        "Lovable": [r"lovable"],
    }

    for framework, patterns in framework_patterns.items():
        for pattern in patterns:
            if pattern and re.search(pattern, content_lower):
                if framework not in frameworks:
                    frameworks.append(framework)
                break

    if not frameworks:
        return "Unknown"

    return " / ".join(frameworks)


def extract_high_level_concepts(content):
    """Extract high-level concepts discussed."""
    concepts = []
    content_lower = content.lower()

    concept_patterns = {
        "Tracing / Distributed Tracing": [r"tracing", r"distributed trac", r"spans"],
        "Logs / Logging": [r"\blogs\b", r"logging", r"structured logs"],
        "Session Replay": [r"session replay", r"replay"],
        "Source Maps / Debug IDs": [r"source ?maps?", r"debug id"],
        "Seer (AI Debugging)": [r"\bseer\b"],
        "MCP (Model Context Protocol)": [r"\bmcp\b", r"model context protocol"],
        "Agent Monitoring": [r"agent monitor", r"llm monitor", r"ai monitor"],
        "Alerts": [r"\balerts?\b"],
        "OTel / OpenTelemetry": [r"otel", r"opentelemetry", r"open telemetry"],
        "Profiling": [r"profiling", r"profiler"],
        "Dashboards": [r"dashboard"],
        "Performance": [r"performance", r"n\+1", r"lcp", r"latency"],
        "Pricing / Billing": [r"pricing", r"billing", r"cost", r"\$"],
        "HIPAA / Compliance": [r"hipaa", r"compliance", r"gdpr"],
        "Onboarding": [r"onboarding", r"getting started"],
        "Spotlight": [r"spotlight"],
        "Error Monitoring": [r"error monitor"],
        "Projects / Environments": [r"project.*environment", r"environment.*project"],
        "Quotas / Sampling": [r"quota", r"sampling", r"sample rate"],
    }

    for concept, patterns in concept_patterns.items():
        for pattern in patterns:
            if re.search(pattern, content_lower):
                if concept not in concepts:
                    concepts.append(concept)
                break

    if not concepts:
        return "General Overview"

    return " / ".join(concepts[:3])  # Limit to top 3


def extract_technical_issues(content):
    """Extract technical issues and patterns from content."""
    issues = []
    content_lower = content.lower()

    # Early exit for no-show/cancelled
    if "no-show" in content_lower or "no show" in content_lower:
        return "No-show"
    if "cancelled" in content_lower or "canceled" in content_lower:
        return "Cancelled"
    if len(content.strip()) < 30:
        return "No content recorded"

    issue_patterns = {
        "Source maps uploaded but not linked": [r"source ?maps?.*not linked", r"maps not link", r"sourcemap.*issue"],
        "Debug ID missing": [r"debug id missing", r"missing debug id", r"debug.*id"],
        "SDK init confusion": [r"sdk init", r"initialization.*confus", r"init.*confus", r"confused.*initialize"],
        "Old SDK version": [r"old sdk", r"sdk v\d", r"outdated sdk", r"legacy.*sdk"],
        "Environment config issues": [r"environment.*config", r"env.*config", r"dev.*prod.*mix", r"multi.*env"],
        "Cloudflare Workers compatibility": [r"cloudflare.*issue", r"worker.*issue", r"cf worker", r"cloudflare.*not"],
        "OTel data quality concerns": [r"otel.*quality", r"otel.*delay", r"trace.*weird", r"opentelemetry.*issue"],
        "Dashboard/UI confusion": [r"dashboard.*confus", r"ui.*confus", r"don't understand.*dashboard"],
        "Third-party plugin noise": [r"plugin.*error", r"third.party.*noise", r"3rd party.*error"],
        "Middleware routing conflict": [r"middleware.*conflict", r"routing.*conflict", r"/monitoring.*route"],
        "GitHub app on personal account": [r"github.*personal", r"gh app.*personal", r"gh.*installed.*personal"],
        "Code mapping save failure": [r"code mapping.*fail", r"mapping.*save.*fail"],
        "Missing stack traces": [r"missing stack trace", r"stack trace.*missing", r"no stack trace"],
        "Bill shock / surprise charges": [r"surprise bill", r"bill shock", r"\$\d+.*surprise", r"unexpected.*bill"],
        "Build system issues": [r"build.*issue", r"webpack.*issue", r"bundler.*issue", r"turbopack"],
        "Trial user setup": [r"trial.*setup", r"trial user.*help", r"trial.*config"],
        "Mobile insights missing": [r"mobile.*missing", r"cold.*start.*missing", r"warm.*start"],
        "Microservices filtering issues": [r"microservice.*filter", r"filter.*host app", r"host app.*data"],
        "Seer repos not working": [r"seer.*repo.*not", r"repos not working"],
        "Session replay setup": [r"session replay.*set", r"replay.*config", r"privacy.*replay"],
        "Tracing setup help": [r"tracing.*set", r"distributed.*trac.*help", r"span.*config"],
        "Logs configuration": [r"log.*config", r"logging.*set", r"structured.*log"],
        "Alerts configuration": [r"alert.*config", r"alert.*set", r"notification.*set"],
        "Profiling setup": [r"profil.*set", r"profil.*config"],
        "N+1 query issues": [r"n\+1", r"n \+ 1", r"database.*query.*slow"],
        "Sampling rate questions": [r"sampl.*rate", r"sample.*config", r"quota.*limit"],
        "Privacy/GDPR concerns": [r"gdpr", r"privacy.*concern", r"pii", r"hipaa"],
        "Vercel deployment": [r"vercel.*deploy", r"vercel.*release", r"vercel.*source"],
        "Pricing/cost questions": [r"pric.*question", r"cost.*concern", r"billing.*help"],
    }

    for issue, patterns in issue_patterns.items():
        for pattern in patterns:
            if re.search(pattern, content_lower):
                if issue not in issues:
                    issues.append(issue)
                break

    # If we found issues, return them
    if issues:
        return "; ".join(issues[:3])  # Limit to top 3

    # Try to extract meaningful summary from content
    # Look for key phrases that describe the call purpose
    summary_patterns = [
        (r"helped?\s+(?:him|her|them|us)?\s*(?:to\s+)?set\s*up\s+(\w+(?:\s+\w+)?)", "Setup help: {}"),
        (r"demo(?:ed|nstrat)?\s+(?:for\s+)?(?:them\s+)?(\w+(?:\s+\w+)?)", "Demoed: {}"),
        (r"wanted\s+to\s+(?:know|learn|understand)\s+(?:about\s+)?(\w+(?:\s+\w+)?)", "Wanted to learn: {}"),
        (r"interested\s+in\s+(\w+(?:\s+\w+)?)", "Interest in: {}"),
        (r"struggled?\s+with\s+(\w+(?:\s+\w+)?)", "Struggled with: {}"),
        (r"confused?\s+(?:about|by)\s+(\w+(?:\s+\w+)?)", "Confusion about: {}"),
        (r"already\s+(?:using|had)\s+(\w+(?:\s+\w+)?)", "Already using: {}"),
        (r"needs?\s+(?:help\s+with\s+)?(\w+(?:\s+\w+)?)", "Needs: {}"),
    ]

    for pattern, template in summary_patterns:
        match = re.search(pattern, content_lower)
        if match:
            extracted = match.group(1).strip()
            if len(extracted) > 3:
                return template.format(extracted.title())

    # Fall back to extracting first meaningful sentence
    sentences = re.split(r'[.\n]', content)
    for sentence in sentences:
        sentence = sentence.strip()
        # Skip very short or non-informative sentences
        if len(sentence) < 20:
            continue
        if sentence.lower().startswith(("his ", "her ", "their ", "the ", "we ", "they ")):
            # Clean and return truncated sentence
            clean = re.sub(r'\s+', ' ', sentence)
            if len(clean) > 80:
                clean = clean[:77] + "..."
            return clean

    # Last resort - check for tech stack mentions as context
    if "next.js" in content_lower or "nextjs" in content_lower:
        return "Next.js setup/configuration"
    if "react native" in content_lower:
        return "React Native integration"
    if "fastapi" in content_lower:
        return "FastAPI/Python setup"

    return "General discussion; see notes"


def classify_persona(content, call_intent):
    """Classify the caller persona."""
    content_lower = content.lower()

    if call_intent == "No-show":
        return "No-show/Unknown"

    if call_intent == "Cancelled":
        return "No-show/Unknown"

    # Check for AI/LLM builder
    ai_keywords = ["llm", "ai ", "agent monitor", "langfuse", "openai", "anthropic",
                   "pydantic ai", "ai video", "ai app", "ai platform"]
    if any(kw in content_lower for kw in ai_keywords):
        return "AI/LLM Builder"

    # Check for switcher
    switch_keywords = ["switching", "migrating", "coming from", "datadog", "betterstack",
                      "appcenter", "langfuse", "raygun", "moving from", "switching to"]
    if any(kw in content_lower for kw in switch_keywords):
        return "Switcher"

    # Check for explorer/evaluator
    explorer_keywords = ["demo", "overview", "exploratory", "evaluating", "comparing",
                        "getting started", "learning", "first time", "new to"]
    if any(kw in content_lower for kw in explorer_keywords):
        return "Explorer/Evaluator"

    # Check for technical implementer
    if call_intent == "Real Needs":
        return "Technical Implementer"

    return "Explorer/Evaluator"


def analyze_pages(pages):
    """Analyze all pages and extract structured data."""
    calls_data = []

    for page in pages:
        date_info = page.get("properties", {}).get("Date", {})
        if isinstance(date_info, dict):
            date_str = date_info.get("start", "Unknown")
        else:
            date_str = "Unknown"

        content = extract_plain_text(page.get("content_blocks", []))
        org_type = page.get("properties", {}).get("Org Type", "Unknown")

        call_intent = classify_call_intent(content, page.get("properties", {}))
        tech_stack = extract_tech_stack(content)
        high_level = extract_high_level_concepts(content)
        tech_issues = extract_technical_issues(content)
        persona = classify_persona(content, call_intent)

        calls_data.append({
            "date": date_str,
            "call_intent": call_intent,
            "tech_stack": tech_stack,
            "high_level_concepts": high_level,
            "technical_issues": tech_issues,
            "persona": persona,
            "org_type": org_type if org_type else "Unknown",
            "content": content,
        })

    return calls_data


def compute_totals(calls_data):
    """Compute totals/aggregates from calls data."""
    total_calls = len(calls_data)

    # Call Outcomes
    call_outcomes = Counter(c["call_intent"] for c in calls_data)

    # Org Types (consolidate empty/None/Unknown)
    org_types = Counter()
    for c in calls_data:
        org = c["org_type"]
        if not org or org == "None" or org == "Unknown" or org.strip() == "":
            org_types["None/Unknown"] += 1
        else:
            org_types[org] += 1

    # Call Intent Personas
    personas = Counter(c["persona"] for c in calls_data)

    # Web Frameworks (extract individual frameworks)
    framework_counts = Counter()
    for c in calls_data:
        if c["tech_stack"] != "Unknown":
            for fw in c["tech_stack"].split(" / "):
                fw = fw.strip()
                if fw:
                    framework_counts[fw] += 1

    # AI/LLM Analysis
    ai_keywords = {
        "Seer (AI Debugging)": ["seer"],
        "LLM/LLM Monitoring": ["llm monitor", "llm observ"],
        "MCP (Model Context Protocol)": ["mcp", "model context protocol"],
        "Agent Monitoring": ["agent monitor"],
        "ChatGPT mentioned": ["chatgpt"],
        "Pydantic AI": ["pydantic ai"],
        "AI Video Platform": ["ai video"],
        "Vibe Coding": ["vibe cod", "ai assisted dev", "ai-assisted"],
    }

    ai_counts = Counter()
    ai_calls = 0
    for c in calls_data:
        content_lower = c["content"].lower()
        has_ai = False
        for ai_item, patterns in ai_keywords.items():
            if any(p in content_lower for p in patterns):
                ai_counts[ai_item] += 1
                has_ai = True
        if has_ai:
            ai_calls += 1

    # Technical Issues & Patterns (aggregate)
    tech_issue_keywords = {
        "Source Maps / Debug IDs": ["source ?map", "debug id", "sourcemap"],
        "SDK Configuration": ["sdk init", "sdk config", "initialization", "old sdk", "sdk v\\d"],
        "Environment Separation": ["environment.*config", "dev.*prod", "multi.*env", "env.*separation"],
        "Cloudflare Workers Compatibility": ["cloudflare.*worker", "cf worker", "worker.*issue"],
        "OTel Data Quality": ["otel.*quality", "otel.*delay", "opentelemetry.*issue", "trace.*weird"],
        "Dashboard/UI Confusion": ["dashboard.*confus", "ui.*confus", "don't understand"],
        "Third-party Plugin Noise": ["plugin.*error", "third.party", "3rd party"],
        "Session Replay Setup": ["session replay.*set", "replay.*config", "privacy.*replay"],
        "Distributed Tracing Setup": ["tracing.*set", "distributed.*trac.*help", "span.*config"],
        "Logs Configuration": ["log.*config", "logging.*set", "structured.*log"],
        "Alerts Configuration": ["alert.*config", "alert.*set"],
        "N+1 Query Issues": ["n\\+1", "n \\+ 1", "database.*query.*slow"],
        "Sampling / Quotas": ["sampl.*rate", "sample.*config", "quota", "spike.*protect"],
        "Privacy / GDPR / HIPAA": ["gdpr", "privacy.*concern", "pii", "hipaa", "compliance"],
        "Billing / Cost Concerns": ["pric.*question", "cost.*concern", "billing", "surprise.*bill", "bill.*shock"],
        "Mobile Insights": ["mobile.*insight", "cold.*start", "warm.*start", "mobile.*missing"],
        "Microservices Filtering": ["microservice.*filter", "filter.*host", "host app"],
        "GitHub Integration": ["github.*personal", "gh app", "github.*install"],
        "Code Mapping": ["code mapping", "mapping.*fail"],
    }

    tech_issues = Counter()
    for c in calls_data:
        content_lower = c["content"].lower()
        for issue, patterns in tech_issue_keywords.items():
            for pattern in patterns:
                if re.search(pattern, content_lower):
                    tech_issues[issue] += 1
                    break

    # Feature Requests (aggregate)
    feature_request_keywords = {
        "Agency / Referral Program": ["agency", "referral", "freelancer.*client", "partner.*program"],
        "Premium Support Service": ["premium support", "implementation help", "paid support", "support.*service"],
        "Shared Slack Channel": ["slack channel", "direct support", "slack.*support"],
        "Data Exports": ["data export", "monthly export", "export.*data", "automated export"],
        "Dashboard Widget Linking": ["widget.*link", "hover.*correlation", "dashboard.*widget"],
        "Natural Query Language": ["typing.*query", "natural.*query", "user\\.email is"],
        "Learning Resources": ["learning.*resource", "sentry academy", "onboarding.*resource", "junior.*learn"],
        "Pricing Page Clarity": ["pricing.*page", "pricing.*clear", "what's included", "trial.*include"],
        "Infra Monitoring": ["infra.*monitor", "cpu.*monitor", "ram.*monitor", "server.*monitor"],
        "Customer Story Interest": ["customer story", "case study", "blog.*story"],
    }

    feature_requests = Counter()
    for c in calls_data:
        content_lower = c["content"].lower()
        for feature, patterns in feature_request_keywords.items():
            for pattern in patterns:
                if re.search(pattern, content_lower):
                    feature_requests[feature] += 1
                    break

    # Mobile/Native (aggregate)
    mobile_keywords = {
        "React Native": ["react native"],
        "Flutter": ["flutter"],
        "Kotlin Multiplatform": ["kotlin multiplatform", "kotlin kmp", "kmp"],
        "MAUI": ["\\bmaui\\b", "xamarin"],
        "iOS": ["\\bios\\b", "swift", "objective-c"],
        "Android": ["\\bandroid\\b", "kotlin(?! multiplatform)"],
        "Mobile (General)": ["mobile app", "mobile insight", "mobile sdk"],
    }

    mobile_counts = Counter()
    for c in calls_data:
        content_lower = c["content"].lower()
        for mobile, patterns in mobile_keywords.items():
            for pattern in patterns:
                if re.search(pattern, content_lower):
                    mobile_counts[mobile] += 1
                    break

    # Infrastructure (aggregate)
    infra_keywords = {
        "Cloudflare Workers": ["cloudflare worker", "cf worker"],
        "Supabase": ["supabase"],
        "Vercel": ["vercel"],
        "Netlify": ["netlify"],
        "AWS": ["\\baws\\b", "amazon web", "lambda"],
        "Nginx": ["nginx"],
        "Docker": ["docker", "container"],
        "Kubernetes": ["kubernetes", "k8s"],
        "DigitalOcean": ["digitalocean", "digital ocean"],
        "Hetzner": ["hetzner"],
        "Deno": ["\\bdeno\\b"],
    }

    infra_counts = Counter()
    for c in calls_data:
        content_lower = c["content"].lower()
        for infra, patterns in infra_keywords.items():
            for pattern in patterns:
                if re.search(pattern, content_lower):
                    infra_counts[infra] += 1
                    break

    # Competitor Mentions (aggregate)
    competitor_keywords = {
        "Datadog": ["datadog", "data dog"],
        "BetterStack": ["betterstack", "better stack", "logtail"],
        "AppCenter": ["appcenter", "app center"],
        "LangFuse": ["langfuse", "lang fuse"],
        "Raygun": ["raygun", "ray gun"],
        "PostHog": ["posthog", "post hog"],
        "New Relic": ["new relic", "newrelic"],
        "Splunk": ["splunk"],
        "Elastic/ELK": ["elastic", "elasticsearch", "elk stack"],
        "Bugsnag": ["bugsnag"],
        "Rollbar": ["rollbar"],
        "LogRocket": ["logrocket", "log rocket"],
    }

    competitor_counts = Counter()
    for c in calls_data:
        content_lower = c["content"].lower()
        for competitor, patterns in competitor_keywords.items():
            for pattern in patterns:
                if re.search(pattern, content_lower):
                    competitor_counts[competitor] += 1
                    break

    return {
        "total_calls": total_calls,
        "call_outcomes": call_outcomes,
        "org_types": org_types,
        "personas": personas,
        "frameworks": framework_counts,
        "ai_analysis": ai_counts,
        "ai_calls_total": ai_calls,
        "tech_issues": tech_issues,
        "feature_requests": feature_requests,
        "mobile": mobile_counts,
        "infrastructure": infra_counts,
        "competitors": competitor_counts,
    }


def write_calls_csv(calls_data, filepath):
    """Write calls data to CSV."""
    # Sort by date
    calls_data.sort(key=lambda x: x["date"] if x["date"] != "Unknown" else "9999-99-99")

    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["Date", "Call Intent", "Tech Stack / Frameworks", "High-Level Concepts"])

        for call in calls_data:
            writer.writerow([
                call["date"],
                call["call_intent"],
                call["tech_stack"],
                call["high_level_concepts"],
            ])

    print(f"Wrote {len(calls_data)} calls to {filepath}")


def write_totals_csv(totals, total_calls, filepath):
    """Write totals to CSV with specified order."""
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["CATEGORY", "ITEM", "COUNT", "PERCENTAGE", "NOTES"])

        # 1. Call Outcomes
        writer.writerow(["Call Outcomes", "", "", "", ""])
        for item, count in totals["call_outcomes"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = {
                "Real Needs": "Technical troubleshooting / specific blockers / implementation help",
                "General": "Exploratory demos / product overview / getting started",
                "No-show": "Did not attend scheduled call",
                "Cancelled": "Cancelled before call",
            }.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow(["", "TOTAL CALLS", total_calls, "100%", ""])
        writer.writerow([])

        # 2. Org Types
        writer.writerow(["Org Types", "", "", "", ""])
        for item, count in totals["org_types"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = {
                "Trial": "Active trial users",
                "Developer": "On free plan",
                "Team": "Paid team plan",
                "Business": "Business tier",
                "None/Unknown": "Not specified or no-show",
            }.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow([])

        # 3. Call Intent Personas
        writer.writerow(["Call Intent Personas", "", "", "", ""])
        persona_notes = {
            "Technical Implementer": "Has specific technical blockers; needs config help; already using Sentry",
            "Explorer/Evaluator": "Wants overview; comparing tools; early in journey",
            "Switcher": "Coming from Datadog/BetterStack/AppCenter/LangFuse; cost or feature driven",
            "AI/LLM Builder": "Building AI apps; needs Agent Monitoring / LLM observability",
            "No-show/Unknown": "Did not engage",
        }
        for item, count in totals["personas"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = persona_notes.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow([])

        # 4. Web Frameworks
        writer.writerow(["Web Frameworks", "", "", "", ""])
        framework_notes = {
            "Next.js": "Most common; often with sourcemap/environment issues",
            "FastAPI": "High concentration in AI/Agent apps",
            "React": "Mix of legacy and modern setups",
            "Django": "Often paired with React/Vue frontend",
            "SvelteKit": "Associated with Cloudflare Workers issues",
            "WordPress": "High friction; no official plugin; 3rd party plugin noise",
            "Express": "Node.js backend",
            "React Native": "Strong interest in distributed tracing to backend",
            "Flutter": "Session replay availability confusion",
            "Kotlin Multiplatform": "SDK init confusion (shared vs native)",
            "MAUI": "AppCenter migration; missing mobile insights",
        }
        for item, count in totals["frameworks"].most_common(15):
            pct = f"{count/total_calls*100:.0f}%"
            notes = framework_notes.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow([])

        # 5. AI/LLM Analysis
        writer.writerow(["AI/LLM Analysis", "", "", "", ""])
        writer.writerow(["", "Calls discussing AI/LLM", totals["ai_calls_total"],
                        f"{totals['ai_calls_total']/total_calls*100:.0f}%",
                        "Specific AI-related topics mentioned"])
        ai_notes = {
            "Seer (AI Debugging)": "Most mentioned AI feature",
            "LLM/LLM Monitoring": "General LLM discussion",
            "MCP (Model Context Protocol)": "Interest in production data to LLMs",
            "Agent Monitoring": "LLM observability for AI apps",
            "ChatGPT mentioned": "Competitor/alternative reference",
            "Pydantic AI": "AI framework in use",
            "AI Video Platform": "Building AI product",
            "Vibe Coding": "AI-assisted development style",
        }
        for item, count in totals["ai_analysis"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = ai_notes.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow([])

        # 6. Technical Issues
        writer.writerow(["Technical Issues", "", "", "", ""])
        tech_notes = {
            "Source Maps / Debug IDs": "Maps uploaded but not linked; missing debug IDs",
            "SDK Configuration": "Init confusion; old SDK versions; commented-out config",
            "Environment Separation": "Dev/prod traffic mixing; multi-env setup questions",
            "Cloudflare Workers Compatibility": "Console logging and SQL capture issues",
            "OTel Data Quality": "Delays; weird trace structure; shallow visibility",
            "Dashboard/UI Confusion": "Don't understand what they're looking at",
            "Third-party Plugin Noise": "WordPress ecosystem errors; plugin conflicts",
            "Session Replay Setup": "Privacy controls and sampling questions",
            "Distributed Tracing Setup": "BE+FE correlation; span configuration",
            "Logs Configuration": "Structured logs; 5GB free tier questions",
            "Alerts Configuration": "Span-based alerts; notification setup",
            "N+1 Query Issues": "Database query optimization; LCP impact",
            "Sampling / Quotas": "Rate limiting; spike protection; custom sampling",
            "Privacy / GDPR / HIPAA": "Compliance requirements; data handling",
            "Billing / Cost Concerns": "Cost predictability; surprise bills; Datadog comparison",
            "Mobile Insights": "Cold/warm start data; mobile-specific metrics",
            "Microservices Filtering": "Host app data showing instead of service data",
            "GitHub Integration": "App installed on personal account not org",
            "Code Mapping": "Save failures; linking issues",
        }
        for item, count in totals["tech_issues"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = tech_notes.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow([])

        # 7. Mobile/Native
        writer.writerow(["Mobile/Native", "", "", "", ""])
        mobile_notes = {
            "React Native": "Strong interest in distributed tracing to backend",
            "Flutter": "Session replay availability confusion",
            "Kotlin Multiplatform": "SDK init confusion (shared vs native)",
            "MAUI": "AppCenter migration; missing mobile insights",
            "iOS": "Native iOS development",
            "Android": "Native Android development",
            "Mobile (General)": "General mobile SDK questions",
        }
        for item, count in totals["mobile"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = mobile_notes.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow([])

        # 8. Infrastructure
        writer.writerow(["Infrastructure", "", "", "", ""])
        infra_notes = {
            "Cloudflare Workers": "Runtime compatibility issues (logging + DB instrumentation)",
            "Supabase": "Edge functions setup",
            "Vercel": "Deployment and release integration",
            "Netlify": "Frontend hosting integration",
            "AWS": "Lambda and AWS services",
            "Nginx": "Static sites; OTel exporter interest",
            "Docker": "Container deployments",
            "Kubernetes": "K8s orchestration",
            "DigitalOcean": "Infra monitoring requests (CPU/RAM)",
            "Hetzner": "Backend hosting",
            "Deno": "Deno runtime support",
        }
        for item, count in totals["infrastructure"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = infra_notes.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow([])

        # 9. Competitor Mentions
        writer.writerow(["Competitor Mentions", "", "", "", ""])
        competitor_notes = {
            "Datadog": "Cost concerns; complexity; switching away",
            "BetterStack": "Bill shock on logs; switching to Sentry",
            "AppCenter": "Migrating to Sentry (MAUI)",
            "LangFuse": "LLM observability; switching to Agent Monitoring",
            "Raygun": "Needs something more sophisticated",
            "PostHog": "Using alongside Sentry for session replay",
            "New Relic": "APM comparison",
            "Splunk": "Log management comparison",
            "Elastic/ELK": "Self-hosted logging alternative",
            "Bugsnag": "Error monitoring comparison",
            "Rollbar": "Error monitoring comparison",
            "LogRocket": "Session replay comparison",
        }
        for item, count in totals["competitors"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = competitor_notes.get(item, "")
            writer.writerow(["", item, count, pct, notes])
        writer.writerow([])

        # 10. Feature Requests
        writer.writerow(["Feature Requests", "", "", "", ""])
        feature_notes = {
            "Agency / Referral Program": "Freelancers want to set up for multiple clients",
            "Premium Support Service": "Willing to pay for implementation help",
            "Shared Slack Channel": "Direct support channel request",
            "Data Exports": "Automated exports from Traces Explorer",
            "Dashboard Widget Linking": "Hover correlation between widgets",
            "Natural Query Language": "Prefers typing 'user.email is X' over dropdowns",
            "Learning Resources": "Sentry Academy / Day One onboarding for juniors",
            "Pricing Page Clarity": "What's included; what changes after trial",
            "Infra Monitoring": "CPU/RAM monitoring like Datadog",
            "Customer Story Interest": "Interested in being featured in case study",
        }
        for item, count in totals["feature_requests"].most_common():
            pct = f"{count/total_calls*100:.0f}%"
            notes = feature_notes.get(item, "")
            writer.writerow(["", item, count, pct, notes])

    print(f"Wrote totals to {filepath}")


def main():
    """Main function to analyze calls and generate CSVs."""
    print("Loading raw data...")
    with open(RAW_DATA, 'r', encoding='utf-8') as f:
        pages = json.load(f)

    print(f"Analyzing {len(pages)} pages...")
    calls_data = analyze_pages(pages)

    print("Computing totals...")
    totals = compute_totals(calls_data)

    print("Writing CSVs...")
    write_calls_csv(calls_data, CALLS_CSV)
    write_totals_csv(totals, totals["total_calls"], TOTALS_CSV)

    print("\nDone!")
    print(f"  - Calls CSV: {CALLS_CSV}")
    print(f"  - Totals CSV: {TOTALS_CSV}")


if __name__ == "__main__":
    main()
