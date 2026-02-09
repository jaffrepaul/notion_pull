"""Analyze call data from SQLite database and generate CSV/Excel reports."""

import csv
import re
from pathlib import Path
from collections import Counter
import pandas as pd
from .call_db import CallDatabase, load_raw_data_to_db

DATA_DIR = Path(__file__).parent.parent / "data"
CALLS_CSV = DATA_DIR / "analysis_calls.csv"
TOTALS_CSV = DATA_DIR / "analysis_totals.csv"
EXCEL_FILE = DATA_DIR / "call_analysis.xlsx"


def extract_tech_stack(content: str) -> str:
    """Extract tech stack/frameworks from content."""
    frameworks = []
    content_lower = content.lower()

    framework_patterns = {
        "Next.js": [r"next\.?js", r"nextjs"],
        "React": [r"\breact\b(?! native)"],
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
        "WordPress": [r"wordpress"],
        "Java Spring Boot": [r"spring boot", r"java spring"],
        "Python": [r"\bpython\b"],
        "Celery": [r"celery"],
        "Supabase": [r"supabase"],
        "Deno": [r"\bdeno\b"],
        "Cloudflare Workers": [r"cloudflare worker"],
        "Drizzle ORM": [r"drizzle"],
        "MAUI": [r"\bmaui\b"],
        "Astro": [r"\bastro\b"],
        "Remix": [r"\bremix\b"],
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
            if re.search(pattern, content_lower):
                if framework not in frameworks:
                    frameworks.append(framework)
                break

    return " / ".join(frameworks) if frameworks else "Unknown"


def extract_high_level_concepts(content: str) -> str:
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
        "OTel / OpenTelemetry": [r"otel", r"opentelemetry"],
        "Profiling": [r"profiling", r"profiler"],
        "Dashboards": [r"dashboard"],
        "Performance": [r"performance", r"n\+1", r"lcp", r"latency"],
        "Pricing / Billing": [r"pricing", r"billing", r"cost"],
        "Onboarding": [r"onboarding", r"getting started"],
        "Error Monitoring": [r"error monitor"],
    }

    for concept, patterns in concept_patterns.items():
        for pattern in patterns:
            if re.search(pattern, content_lower):
                if concept not in concepts:
                    concepts.append(concept)
                break

    return " / ".join(concepts[:3]) if concepts else "General Overview"


def classify_persona(content: str, outcome: str, intent: str) -> str:
    """Classify the caller persona."""
    if outcome == 'No-show':
        return 'No-show/Unknown'
    if outcome == 'Cancelled':
        return 'No-show/Unknown'

    content_lower = content.lower()

    # AI/LLM builder
    if any(kw in content_lower for kw in ['llm', 'ai ', 'agent monitor', 'langfuse', 'openai', 'anthropic', 'pydantic ai', 'ai video']):
        return 'AI/LLM Builder'

    # Switcher
    if any(kw in content_lower for kw in ['switching', 'migrating', 'coming from', 'datadog', 'betterstack', 'appcenter', 'langfuse', 'raygun']):
        return 'Switcher'

    # Explorer/Evaluator
    if any(kw in content_lower for kw in ['demo', 'overview', 'exploratory', 'evaluating', 'comparing', 'getting started']):
        return 'Explorer/Evaluator'

    # Technical Implementer (default for Real Needs)
    if intent == 'Real Needs':
        return 'Technical Implementer'

    return 'Explorer/Evaluator'


def compute_aggregates(calls: list) -> dict:
    """Compute all aggregate statistics from calls."""
    total = len(calls)

    # Basic counts from database (already classified)
    outcomes = Counter(c['outcome'] for c in calls)
    intents = Counter(c['intent'] for c in calls if c['outcome'] == 'Attended')

    # Org types
    org_types = Counter()
    for c in calls:
        org = c['org_type']
        if not org or org == 'None' or org.strip() == '':
            org_types['None/Unknown'] += 1
        else:
            org_types[org] += 1

    # Personas
    personas = Counter()
    for c in calls:
        content = c['content'] + ' ' + (c['gdoc_content'] or '')
        persona = classify_persona(content, c['outcome'], c['intent'])
        personas[persona] += 1

    # Tech stack (from content)
    tech_counts = Counter()
    for c in calls:
        if c['outcome'] == 'Attended':
            content = c['content'] + ' ' + (c['gdoc_content'] or '')
            tech = extract_tech_stack(content)
            if tech != 'Unknown':
                for t in tech.split(' / '):
                    tech_counts[t.strip()] += 1

    # AI/LLM Analysis
    ai_keywords = {
        "Seer (AI Debugging)": ["seer"],
        "LLM/LLM Monitoring": ["llm monitor", "llm observ"],
        "MCP (Model Context Protocol)": ["mcp", "model context protocol"],
        "Agent Monitoring": ["agent monitor"],
        "ChatGPT mentioned": ["chatgpt"],
        "Pydantic AI": ["pydantic ai"],
        "AI Video Platform": ["ai video"],
        "Vibe Coding": ["vibe cod", "ai assisted", "ai-assisted"],
    }
    ai_counts = Counter()
    ai_calls = 0
    for c in calls:
        content = (c['content'] + ' ' + (c['gdoc_content'] or '')).lower()
        has_ai = False
        for item, patterns in ai_keywords.items():
            if any(p in content for p in patterns):
                ai_counts[item] += 1
                has_ai = True
        if has_ai:
            ai_calls += 1

    # Technical Issues
    tech_issues_keywords = {
        "Source Maps / Debug IDs": ["source ?map", "debug id", "sourcemap"],
        "SDK Configuration": ["sdk init", "sdk config", "initialization"],
        "Environment Separation": ["environment.*config", "dev.*prod", "multi.*env"],
        "Cloudflare Workers": ["cloudflare.*worker", "cf worker"],
        "OTel Data Quality": ["otel.*quality", "otel.*delay"],
        "Dashboard/UI Confusion": ["dashboard.*confus", "ui.*confus"],
        "Session Replay Setup": ["session replay.*set", "replay.*config"],
        "Distributed Tracing Setup": ["tracing.*set", "distributed.*trac.*help"],
        "Logs Configuration": ["log.*config", "logging.*set"],
        "N+1 Query Issues": ["n\\+1", "n \\+ 1"],
        "Sampling / Quotas": ["sampl.*rate", "quota", "spike.*protect"],
        "Privacy / GDPR / HIPAA": ["gdpr", "privacy", "hipaa"],
        "Billing / Cost Concerns": ["billing", "cost.*concern", "surprise.*bill"],
        "Mobile Insights": ["mobile.*insight", "cold.*start"],
        "Microservices Filtering": ["microservice.*filter"],
    }
    tech_issues = Counter()
    for c in calls:
        content = (c['content'] + ' ' + (c['gdoc_content'] or '')).lower()
        for issue, patterns in tech_issues_keywords.items():
            for p in patterns:
                if re.search(p, content):
                    tech_issues[issue] += 1
                    break

    # Mobile/Native
    mobile_keywords = {
        "React Native": ["react native"],
        "Flutter": ["flutter"],
        "Kotlin Multiplatform": ["kotlin multiplatform", "kotlin kmp"],
        "MAUI": ["\\bmaui\\b"],
        "Mobile (General)": ["mobile app", "mobile insight", "mobile sdk"],
    }
    mobile_counts = Counter()
    for c in calls:
        content = (c['content'] + ' ' + (c['gdoc_content'] or '')).lower()
        for item, patterns in mobile_keywords.items():
            for p in patterns:
                if re.search(p, content):
                    mobile_counts[item] += 1
                    break

    # Infrastructure
    infra_keywords = {
        "Cloudflare Workers": ["cloudflare worker"],
        "Supabase": ["supabase"],
        "Vercel": ["vercel"],
        "Netlify": ["netlify"],
        "AWS": ["\\baws\\b", "lambda"],
        "Nginx": ["nginx"],
        "Deno": ["\\bdeno\\b"],
        "DigitalOcean": ["digitalocean"],
        "Hetzner": ["hetzner"],
    }
    infra_counts = Counter()
    for c in calls:
        content = (c['content'] + ' ' + (c['gdoc_content'] or '')).lower()
        for item, patterns in infra_keywords.items():
            for p in patterns:
                if re.search(p, content):
                    infra_counts[item] += 1
                    break

    # Competitor Mentions
    competitor_keywords = {
        "Datadog": ["datadog"],
        "BetterStack": ["betterstack", "better stack"],
        "AppCenter": ["appcenter", "app center"],
        "LangFuse": ["langfuse"],
        "Raygun": ["raygun"],
        "PostHog": ["posthog"],
    }
    competitor_counts = Counter()
    for c in calls:
        content = (c['content'] + ' ' + (c['gdoc_content'] or '')).lower()
        for item, patterns in competitor_keywords.items():
            for p in patterns:
                if re.search(p, content):
                    competitor_counts[item] += 1
                    break

    # Feature Requests
    feature_keywords = {
        "Agency / Referral Program": ["agency", "referral", "freelancer"],
        "Premium Support Service": ["premium support", "implementation help"],
        "Shared Slack Channel": ["slack channel", "direct support"],
        "Data Exports": ["data export", "monthly export"],
        "Infra Monitoring": ["infra.*monitor", "cpu.*monitor", "ram.*monitor"],
        "Learning Resources": ["learning.*resource", "sentry academy"],
        "Pricing Page Clarity": ["pricing.*page", "pricing.*clear"],
    }
    feature_counts = Counter()
    for c in calls:
        content = (c['content'] + ' ' + (c['gdoc_content'] or '')).lower()
        for item, patterns in feature_keywords.items():
            for p in patterns:
                if re.search(p, content):
                    feature_counts[item] += 1
                    break

    return {
        'total': total,
        'outcomes': outcomes,
        'intents': intents,
        'org_types': org_types,
        'personas': personas,
        'tech_stack': tech_counts,
        'ai_analysis': ai_counts,
        'ai_calls_total': ai_calls,
        'tech_issues': tech_issues,
        'mobile': mobile_counts,
        'infrastructure': infra_counts,
        'competitors': competitor_counts,
        'feature_requests': feature_counts,
    }


def extract_technical_issues(content: str) -> str:
    """Extract technical issues and interesting details from content."""
    issues = []
    content_lower = content.lower()

    issue_patterns = {
        "Source maps not linked": ["source ?maps?.*not linked", "maps not link"],
        "Debug ID missing": ["debug id missing", "missing debug id"],
        "SDK init confusion": ["sdk init", "initialization.*confus", "confused.*initialize"],
        "Environment config issues": ["environment.*config", "dev.*prod.*mix", "multi.*env"],
        "Cloudflare Workers issues": ["cloudflare.*worker", "cf worker"],
        "OTel data quality": ["otel.*quality", "otel.*delay", "opentelemetry.*issue"],
        "Dashboard/UI confusion": ["dashboard.*confus", "didn't.*understand.*dashboard"],
        "Third-party plugin noise": ["plugin.*error", "third.party", "3rd party"],
        "Session replay config": ["session replay.*config", "replay.*privacy", "replay.*sample"],
        "Distributed tracing setup": ["distributed.*trac", "trace.*propagat"],
        "Logs configuration": ["log.*config", "logging.*set", "structured.*log"],
        "N+1 query issues": ["n\\+1", "n \\+ 1"],
        "Sampling/quota questions": ["sampl.*rate", "quota", "spike.*protect"],
        "Privacy/GDPR/HIPAA": ["gdpr", "privacy.*concern", "hipaa"],
        "Billing concerns": ["billing", "cost.*concern", "surprise.*bill", "pricing"],
        "Mobile insights": ["mobile.*insight", "cold.*start", "warm.*start"],
        "Microservices filtering": ["microservice", "micro service", "host app"],
        "GitHub integration": ["github.*personal", "gh app"],
        "Middleware routing": ["middleware.*conflict", "routing.*conflict"],
        "Old SDK version": ["old.*sdk", "sdk v7", "legacy"],
    }

    for issue, patterns in issue_patterns.items():
        for pattern in patterns:
            if re.search(pattern, content_lower):
                issues.append(issue)
                break

    if issues:
        return "; ".join(issues[:3])

    # Try to extract a brief summary
    if len(content) > 100:
        # Look for key sentences
        sentences = re.split(r'[.\n]', content)
        for sentence in sentences:
            sentence = sentence.strip()
            if 20 < len(sentence) < 100:
                lower = sentence.lower()
                if any(kw in lower for kw in ['help', 'issue', 'problem', 'want', 'need', 'config', 'setup']):
                    return sentence[:80] + ('...' if len(sentence) > 80 else '')

    return "General discussion"


def write_calls_csv(calls: list, filepath: Path):
    """Write calls data to CSV."""
    sorted_calls = sorted(calls, key=lambda x: x['date'] if x['date'] != 'unknown' else '9999-99-99')

    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["Date", "Call Outcome", "Call Intent", "Tech Stack / Frameworks", "High-Level Concepts", "Technical Issues & Patterns"])

        for c in sorted_calls:
            content = c['content'] + ' ' + (c['gdoc_content'] or '')

            if c['outcome'] == 'No-show':
                # Fill with N/A for no-show rows
                writer.writerow([
                    c['date'],
                    c['outcome'],
                    'N/A',
                    'N/A',
                    'N/A',
                    'N/A',
                ])
            else:
                tech = extract_tech_stack(content)
                concepts = extract_high_level_concepts(content)
                tech_issues = extract_technical_issues(content)

                writer.writerow([
                    c['date'],
                    c['outcome'],
                    c['intent'],
                    tech if tech != 'Unknown' else 'N/A',
                    concepts,
                    tech_issues,
                ])

    print(f"Wrote {len(calls)} calls to {filepath}")


def write_totals_csv(agg: dict, filepath: Path):
    """Write totals to CSV."""
    total = agg['total']
    attended = agg['outcomes'].get('Attended', 0)

    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["CATEGORY", "ITEM", "COUNT", "PERCENTAGE", "NOTES"])

        # 1. Call Outcomes (with renamed items)
        writer.writerow(["Call Outcomes", "", "", "", ""])
        # Map internal names to display names
        outcome_display = {
            "Attended": None,  # Split into Real Sentry Needs and General Understanding
            "No-show": "No-show",
        }
        # Get Real Needs and General counts from intents
        real_needs = agg['intents'].get('Real Needs', 0)
        general = agg['intents'].get('General', 0)
        noshow = agg['outcomes'].get('No-show', 0)

        writer.writerow(["", "Real Sentry Needs", real_needs, f"{real_needs/total*100:.0f}%",
                        "Technical troubleshooting / specific blockers / implementation help"])
        writer.writerow(["", "General Understanding", general, f"{general/total*100:.0f}%",
                        "Exploratory demos / product overview / getting started"])
        writer.writerow(["", "No-show", noshow, f"{noshow/total*100:.0f}%",
                        "Did not attend scheduled call"])
        writer.writerow(["", "TOTAL CALLS", total, "100%", ""])
        writer.writerow([])

        # 2. Org Types
        writer.writerow(["Org Types", "", "", "", ""])
        org_notes = {
            "Trial": "Active trial users",
            "Developer": "On free plan",
            "Team": "Paid team plan",
            "Business": "Business tier",
            "None/Unknown": "Not specified or no-show",
        }
        for item, count in agg['org_types'].most_common():
            pct = f"{count/total*100:.0f}%"
            writer.writerow(["", item, count, pct, org_notes.get(item, "")])
        writer.writerow([])

        # 3. User Personas (renamed from Call Intent Personas)
        writer.writerow(["User Personas", "", "", "", ""])
        persona_notes = {
            "Technical Implementer": "Has specific technical blockers; needs config help",
            "Explorer/Evaluator": "Wants overview; comparing tools; early in journey",
            "Switcher": "Coming from Datadog/BetterStack/AppCenter; cost or feature driven",
            "AI/LLM Builder": "Building AI apps; needs Agent Monitoring / LLM observability",
            "No-show/Unknown": "Did not engage",
        }
        for item, count in agg['personas'].most_common():
            pct = f"{count/total*100:.0f}%"
            writer.writerow(["", item, count, pct, persona_notes.get(item, "")])
        writer.writerow([])

        # 4. Frameworks (renamed from Web Frameworks)
        writer.writerow(["Frameworks", "", "", "", ""])
        framework_notes = {
            "React": "Most common frontend framework; mix of legacy and modern setups",
            "Next.js": "Popular React meta-framework; often with sourcemap/environment issues",
            "Express": "Node.js backend framework",
            "Python": "Backend language; often with FastAPI or Django",
            "FastAPI": "Modern Python framework; high concentration in AI/Agent apps",
            "React Native": "Cross-platform mobile; strong interest in distributed tracing",
            "Django": "Python web framework; often paired with React/Vue frontend",
            "PHP": "Legacy web language; WordPress ecosystem",
            "Flutter": "Cross-platform mobile; session replay availability questions",
            "Lovable": "AI-assisted development platform",
            "WordPress": "CMS platform; high friction with no official plugin",
            "Nginx": "Web server; static sites and reverse proxy",
            "Ruby": "Backend language; Rails framework",
            "Vue": "Frontend framework; often paired with Django/Python backend",
            "MAUI": ".NET cross-platform; AppCenter migration path",
            "SvelteKit": "Modern frontend; associated with Cloudflare Workers",
            "Kotlin Multiplatform": "Cross-platform mobile; SDK init confusion",
            "Java Spring Boot": "Enterprise Java framework",
            "Astro": "Static site generator",
            "Remix": "React framework",
            "Vite": "Frontend build tool",
            "Celery": "Python task queue",
            "Supabase": "Backend-as-a-service; edge functions",
            "Deno": "JavaScript/TypeScript runtime",
            "Cloudflare Workers": "Edge computing; runtime compatibility issues",
            "Drizzle ORM": "TypeScript ORM",
            "Bolt": "AI-assisted development platform",
            "Pydantic AI": "Python AI framework",
        }
        for item, count in agg['tech_stack'].most_common(15):
            pct = f"{count/total*100:.0f}%"
            note = framework_notes.get(item, "Web/backend framework")
            writer.writerow(["", item, count, pct, note])
        writer.writerow([])

        # 5. Mobile/Native (moved to follow Frameworks)
        writer.writerow(["Mobile/Native", "", "", "", ""])
        mobile_notes = {
            "React Native": "Cross-platform mobile; strong interest in distributed tracing to backend",
            "Flutter": "Cross-platform mobile; session replay availability confusion",
            "Mobile (General)": "General mobile SDK and insights questions",
            "MAUI": ".NET cross-platform; AppCenter migration; missing mobile insights",
            "Kotlin Multiplatform": "Cross-platform mobile; SDK init confusion (shared vs native)",
        }
        for item, count in agg['mobile'].most_common():
            pct = f"{count/total*100:.0f}%"
            note = mobile_notes.get(item, "Mobile platform")
            writer.writerow(["", item, count, pct, note])
        writer.writerow([])

        # 6. AI/LLM Analysis
        writer.writerow(["AI/LLM Analysis", "", "", "", ""])
        writer.writerow(["", "Calls discussing AI/LLM", agg['ai_calls_total'],
                        f"{agg['ai_calls_total']/total*100:.0f}%", "Total calls with AI/LLM topics mentioned"])
        ai_notes = {
            "Seer (AI Debugging)": "Most mentioned AI feature; automated root cause analysis",
            "MCP (Model Context Protocol)": "Interest in production data to LLMs; local dev with Spotlight",
            "Agent Monitoring": "LLM observability for AI apps; tracking AI agent behavior",
            "Vibe Coding": "AI-assisted development style; using LLMs for coding",
            "LLM/LLM Monitoring": "General LLM observability discussion",
            "Pydantic AI": "Python AI framework in use",
            "ChatGPT mentioned": "Competitor/alternative reference for AI debugging",
            "AI Video Platform": "Building AI-powered video product",
        }
        for item, count in agg['ai_analysis'].most_common():
            pct = f"{count/total*100:.0f}%"
            note = ai_notes.get(item, "AI/LLM related topic")
            writer.writerow(["", item, count, pct, note])
        writer.writerow([])

        # 7. Technical Issues
        writer.writerow(["Technical Issues", "", "", "", ""])
        tech_issue_notes = {
            "Session Replay Setup": "Privacy controls; sampling configuration; masking settings",
            "Environment Separation": "Dev/prod traffic mixing; multi-environment setup; quota waste",
            "Distributed Tracing Setup": "BE+FE correlation; trace propagation; span configuration",
            "Logs Configuration": "Structured logs setup; 5GB free tier; Winston/Pino integration",
            "Sampling / Quotas": "Rate limiting; spike protection; custom sampling rates",
            "Source Maps / Debug IDs": "Maps uploaded but not linked; missing debug IDs",
            "Privacy / GDPR / HIPAA": "Compliance requirements; PII handling; data scrubbing",
            "N+1 Query Issues": "Database query optimization; LCP impact; Insights detection",
            "SDK Configuration": "Init confusion; old SDK versions; commented-out config",
            "Billing / Cost Concerns": "Cost predictability; surprise bills; Datadog comparison",
            "Mobile Insights": "Cold/warm start data; mobile-specific metrics missing",
            "Cloudflare Workers": "Runtime compatibility; console logging; SQL capture issues",
            "Microservices Filtering": "Host app data showing instead of service data",
            "Dashboard/UI Confusion": "Users don't understand what they're looking at",
            "Third-party Plugin Noise": "WordPress ecosystem errors; filtering plugin errors",
            "OTel Data Quality": "12hr delays; weird trace structure; shallow visibility",
            "GitHub Integration": "App installed on personal account not org",
            "Old SDK Version": "Legacy SDK versions; migration needed",
        }
        for item, count in agg['tech_issues'].most_common():
            pct = f"{count/total*100:.0f}%"
            note = tech_issue_notes.get(item, "Technical configuration issue")
            writer.writerow(["", item, count, pct, note])
        writer.writerow([])

        # 8. Infrastructure
        writer.writerow(["Infrastructure", "", "", "", ""])
        infra_notes = {
            "Vercel": "Deployment platform; release integration; sourcemap uploads",
            "Nginx": "Web server; static sites; OTel exporter interest",
            "Supabase": "Backend-as-a-service; edge functions setup",
            "Deno": "JavaScript runtime; Supabase functions",
            "AWS": "Lambda and AWS services integration",
            "Cloudflare Workers": "Edge runtime; compatibility issues with logging/DB",
            "Netlify": "Frontend hosting; deployment integration",
            "Hetzner": "Backend hosting provider",
            "DigitalOcean": "Infrastructure; CPU/RAM monitoring requests",
            "Docker": "Container deployments",
            "Kubernetes": "K8s orchestration",
        }
        for item, count in agg['infrastructure'].most_common():
            pct = f"{count/total*100:.0f}%"
            note = infra_notes.get(item, "Infrastructure/hosting platform")
            writer.writerow(["", item, count, pct, note])
        writer.writerow([])

        # 9. Competitor Mentions
        writer.writerow(["Competitor Mentions", "", "", "", ""])
        competitor_notes = {
            "Datadog": "Cost concerns; complexity; users switching away",
            "BetterStack": "Bill shock on logs; users switching to Sentry",
            "Raygun": "Users need something more sophisticated",
            "PostHog": "Using alongside Sentry for session replay",
            "LangFuse": "LLM observability; users switching to Agent Monitoring",
            "AppCenter": "Migrating to Sentry (especially MAUI users)",
            "New Relic": "APM comparison",
            "Splunk": "Log management comparison",
        }
        for item, count in agg['competitors'].most_common():
            pct = f"{count/total*100:.0f}%"
            note = competitor_notes.get(item, "Competitor tool mentioned")
            writer.writerow(["", item, count, pct, note])
        writer.writerow([])

        # 10. Feature Requests
        writer.writerow(["Feature Requests", "", "", "", ""])
        feature_notes = {
            "Infra Monitoring": "CPU/RAM monitoring like Datadog; server metrics",
            "Pricing Page Clarity": "What's included; what changes after trial; tier comparison",
            "Shared Slack Channel": "Direct support channel request; faster response times",
            "Agency / Referral Program": "Freelancers want to set up Sentry for multiple clients",
            "Learning Resources": "Sentry Academy; Day One onboarding; resources for juniors",
            "Premium Support Service": "Willing to pay for implementation help; consulting",
            "Data Exports": "Automated monthly exports from Traces Explorer",
            "Dashboard Widget Linking": "Hover correlation between widgets",
            "Natural Query Language": "Prefers typing 'user.email is X' over dropdown selection",
            "Customer Story Interest": "Interested in being featured in case study/blog",
        }
        for item, count in agg['feature_requests'].most_common():
            pct = f"{count/total*100:.0f}%"
            note = feature_notes.get(item, "Feature request from users")
            writer.writerow(["", item, count, pct, note])

    print(f"Wrote totals to {filepath}")


def write_excel(calls_csv: Path, totals_csv: Path, excel_path: Path):
    """Generate Excel file with Calls and Totals sheets."""
    # Read CSVs with keep_default_na=False and na_filter=False to preserve "N/A" strings
    calls_df = pd.read_csv(calls_csv, keep_default_na=False, na_filter=False)
    totals_df = pd.read_csv(totals_csv, keep_default_na=False, na_filter=False)

    # Ensure all columns are string type to preserve "N/A"
    calls_df = calls_df.astype(str)
    totals_df = totals_df.astype(str)

    # Write to Excel with two sheets
    with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
        calls_df.to_excel(writer, sheet_name='Calls', index=False)
        totals_df.to_excel(writer, sheet_name='Totals', index=False)

    print(f"Wrote Excel file to {excel_path}")


def main():
    """Main function to analyze calls and generate reports."""
    print("Loading data from database...")

    # Ensure database is populated
    if not (DATA_DIR / "calls.db").exists():
        print("Database not found, loading raw data...")
        load_raw_data_to_db()

    # Read from database
    with CallDatabase() as db:
        calls = db.get_all_calls()

    print(f"Loaded {len(calls)} calls from database")

    # Compute aggregates
    print("Computing aggregates...")
    agg = compute_aggregates(calls)

    # Write CSVs
    print("Writing CSVs...")
    write_calls_csv(calls, CALLS_CSV)
    write_totals_csv(agg, TOTALS_CSV)

    # Write Excel
    print("Writing Excel...")
    write_excel(CALLS_CSV, TOTALS_CSV, EXCEL_FILE)

    print("\nDone!")
    print(f"  - Calls CSV: {CALLS_CSV}")
    print(f"  - Totals CSV: {TOTALS_CSV}")
    print(f"  - Excel: {EXCEL_FILE}")


if __name__ == "__main__":
    main()
