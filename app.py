#!/usr/bin/env python3
"""
FANGETHEE v1.0 — Backend Server
8 Anti-Piracy Technologies. Production Ready.
Domain: fangethee.edgeone.dev | API: fangethee2.onrender.com
"""

import os
import re
import time
import socket
import ipaddress
from functools import wraps
from collections import defaultdict

import requests
import whois
import mmh3
import codecs
import dns.resolver
from bs4 import BeautifulSoup, Comment
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

# ── CONFIGURATION ────────────────────────────────────────────────────────

BREVO_API_KEY = os.environ.get('BREVO_API_KEY', '')
FANGETHEE_EMAIL = os.environ.get('FANGETHEE_EMAIL', 'fangethee@proton.me')

CLOUDFLARE_IPS = set()

def load_cloudflare_ips():
    """Fetch Cloudflare public IP ranges once at startup."""
    global CLOUDFLARE_IPS
    try:
        for url in ['https://www.cloudflare.com/ips-v4', 'https://www.cloudflare.com/ips-v6']:
            resp = requests.get(url, timeout=10)
            if resp.status_code == 200:
                for cidr in resp.text.strip().split('\n'):
                    cidr = cidr.strip()
                    if cidr:
                        CLOUDFLARE_IPS.add(ipaddress.ip_network(cidr))
    except Exception as e:
        print(f"[!] Cloudflare IP load failed: {e}")

load_cloudflare_ips()

# ── FLASK APP ────────────────────────────────────────────────────────────

app = Flask(__name__)

# Strict CORS — only your domains
CORS(app, origins=[
    'http://localhost:5000',
    'http://127.0.0.1:5000',
    'http://localhost:8000',
    'http://127.0.0.1:8000',
    'https://fangethee.edgeone.dev',
    'https://fangethee2.onrender.com',
    'null'
])

# ── FRONTEND ROUTES ─────────────────────────────────────────────────────

@app.route('/')
def serve_index():
    """Serve the main landing page."""
    return send_from_directory('.', 'index.html')

@app.route('/<path:path>')
def serve_static(path):
    """Serve any static file from the current directory."""
    try:
        return send_from_directory('.', path)
    except:
        return jsonify({"error": "File not found"}), 404

# ── RATE LIMITER ─────────────────────────────────────────────────────────

rate_cache = defaultdict(list)

def rate_limit(max_requests=5, window_seconds=60):
    """Limit API requests per IP to prevent abuse."""
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            ip = request.remote_addr or '127.0.0.1'
            now = time.time()
            rate_cache[ip] = [t for t in rate_cache[ip] if now - t < window_seconds]
            if len(rate_cache[ip]) >= max_requests:
                return jsonify({
                    "error": "Rate limit exceeded. Please wait.",
                    "retry_in_seconds": window_seconds
                }), 429
            rate_cache[ip].append(now)
            return f(*args, **kwargs)
        return wrapper
    return decorator

# ── INPUT SANITIZER ──────────────────────────────────────────────────────

def sanitize_query(raw_input):
    """Clean user input to prevent injection."""
    if not raw_input:
        raise ValueError("Query cannot be empty.")
    cleaned = re.sub(r'[^a-zA-Z0-9\s\-\.]', '', raw_input)
    cleaned = cleaned.strip()[:100]
    if not cleaned:
        raise ValueError("Query contains no valid characters.")
    return cleaned

# ── HELPER FUNCTIONS ────────────────────────────────────────────────────

def is_cloudflare_ip(ip_str):
    """Check if an IP belongs to Cloudflare's network."""
    try:
        ip = ipaddress.ip_address(ip_str)
        for net in CLOUDFLARE_IPS:
            if ip in net:
                return True
    except ValueError:
        pass
    return False

def resolve_ip(domain):
    """Resolve a domain to its IP address."""
    try:
        return socket.gethostbyname(domain)
    except socket.gaierror:
        return None

def get_nameservers(domain):
    """Retrieve nameservers for a domain."""
    try:
        answers = dns.resolver.resolve(domain, 'NS')
        return [str(ns).lower().rstrip('.') for ns in answers]
    except Exception:
        return []

# ── TECHNOLOGY 1: CRT.SH STALKING ────────────────────────────────────────

def hunt_crtsh(query, limit=15):
    """
    Query Certificate Transparency logs for domains.
    Returns list of domain names found.
    """
    try:
        url = f"https://crt.sh/?q=%25{query}%25&output=json"
        resp = requests.get(url, timeout=25)

        if resp.status_code != 200:
            print(f"[!] CRT.sh returned status {resp.status_code}")
            return []

        data = resp.json()
        domains = set()

        for entry in data:
            name_value = entry.get('name_value', '')
            for d in name_value.split('\n'):
                d = d.strip().lower()
                if d and '*' not in d and not d.startswith('*.') and len(d) < 100:
                    domains.add(d)

        return sorted(domains)[:limit]

    except requests.exceptions.Timeout:
        print("[!] CRT.sh request timed out")
        return []
    except requests.exceptions.RequestException as e:
        print(f"[!] CRT.sh request failed: {e}")
        return []
    except ValueError as e:
        print(f"[!] CRT.sh JSON parse failed: {e}")
        return []

# ── TECHNOLOGY 17: FAVICON HASH CONSTELLATION ────────────────────────────

def favicon_hash(domain):
    """
    Download favicon.ico and compute mmh3 hash.
    Returns integer hash or None if not available.
    """
    for scheme in ['https', 'http']:
        try:
            url = f"{scheme}://{domain}/favicon.ico"
            resp = requests.get(url, timeout=6, allow_redirects=True)

            if resp.status_code == 200 and len(resp.content) > 100:
                b64 = codecs.encode(resp.content, 'base64')
                return mmh3.hash(b64)

        except requests.exceptions.Timeout:
            continue
        except requests.exceptions.RequestException:
            continue
        except Exception:
            continue

    return None

# ── TECHNOLOGY 7a: WHOIS ABUSE CONTACTS ──────────────────────────────────

def get_abuse_contacts(domain):
    """
    Extract abuse-related email addresses from WHOIS data.
    Returns list of unique email strings.
    """
    emails = set()

    try:
        w = whois.whois(domain)

        fields_to_check = [
            'abuse_contact_email',
            'registrar_abuse_contact_email',
            'tech_email',
            'admin_email',
            'email',
            'emails'
        ]

        for field in fields_to_check:
            val = w.get(field)
            if val:
                if isinstance(val, list):
                    for e in val:
                        e_str = str(e).strip().lower()
                        if '@' in e_str and len(e_str) < 100:
                            emails.add(e_str)
                else:
                    e_str = str(val).strip().lower()
                    if '@' in e_str and len(e_str) < 100:
                        emails.add(e_str)

    except whois.parser.PywhoisError:
        pass
    except Exception as e:
        print(f"[!] WHOIS lookup failed for {domain}: {e}")

    return list(emails)

# ── TECHNOLOGY 7b: SEND TAKEDOWN EMAIL (BREVO) ───────────────────────────

def send_takedown_email(to_email, domain, reason="pirated content"):
    """
    Send a DMCA takedown notice via Brevo API.
    Returns True on success, False on failure.
    """
    if not BREVO_API_KEY:
        print(f"[!] No BREVO_API_KEY set. Cannot send email to {to_email}")
        return False

    try:
        from sib_api_v3_sdk import ApiClient, TransactionalEmailsApi, SendSmtpEmail

        config = ApiClient()
        config.api_key['api-key'] = BREVO_API_KEY
        api_instance = TransactionalEmailsApi(ApiClient(config))

        email = SendSmtpEmail(
            sender={"email": FANGETHEE_EMAIL, "name": "Fangethee Anti-Piracy"},
            to=[{"email": to_email}],
            subject=f"DMCA Takedown Notice — {domain}",
            html_content=f"""
            <html>
            <body style="font-family: Arial, sans-serif; color: #333;">
                <h2 style="color: #E50914;">DMCA Takedown Request</h2>
                <p><strong>Infringing Domain:</strong> {domain}</p>
                <p><strong>Reason:</strong> {reason}</p>
                <p>This domain is hosting or distributing copyrighted content
                without authorization from the rights holder.</p>
                <p>Pursuant to the Digital Millennium Copyright Act (DMCA)
                and applicable copyright laws, we request the immediate
                removal of this infringing content.</p>
                <hr>
                <p><em>Sent by Fangethee Anti-Piracy System.</em></p>
            </body>
            </html>
            """
        )

        api_instance.send_transac_email(email)
        print(f"[✓] Takedown sent to {to_email} for {domain}")
        return True

    except ImportError:
        print("[!] Brevo SDK not installed.")
        return False
    except Exception as e:
        print(f"[!] Brevo send failed to {to_email}: {e}")
        return False

# ── TECHNOLOGY 4: REVERSE IP NEIGHBORHOOD SCAN ───────────────────────────

def reverse_ip_scan(ip_address):
    """
    Find all domains hosted on the same IP address.
    Uses HackerTarget free API (50 req/day).
    """
    try:
        url = f"https://api.hackertarget.com/reverseiplookup/?q={ip_address}"
        resp = requests.get(url, timeout=15)

        if resp.status_code != 200:
            return []

        lines = resp.text.strip().split('\n')
        domains = [line.strip().lower() for line in lines
                   if line.strip() and not line.startswith('error')
                   and not line.startswith('API')]

        return domains[:50]

    except requests.exceptions.Timeout:
        return []
    except requests.exceptions.RequestException as e:
        print(f"[!] Reverse IP scan failed for {ip_address}: {e}")
        return []

# ── TECHNOLOGY 20: HTML COMMENT ARCHAEOLOGY ──────────────────────────────

def extract_comments(domain):
    """
    Fetch a domain's HTML and extract all HTML comments.
    Returns list of comment strings.
    """
    comments = []

    for scheme in ['https', 'http']:
        try:
            url = f"{scheme}://{domain}/"
            resp = requests.get(url, timeout=10, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })

            if resp.status_code in [200, 403, 404]:
                soup = BeautifulSoup(resp.text, 'html.parser')
                found = soup.find_all(string=lambda text: isinstance(text, Comment))
                comments = [c.strip() for c in found if c.strip() and len(c.strip()) > 5]
                if comments:
                    break

        except requests.exceptions.Timeout:
            continue
        except requests.exceptions.RequestException:
            continue
        except Exception:
            continue

    return comments[:20]

# ── TECHNOLOGY 22: CORS/SERVER HEADER INHERITANCE ────────────────────────

def fingerprint_headers(domain):
    """
    Perform HTTP HEAD request and extract server-identifying headers.
    """
    info = {
        'server': '',
        'x_powered_by': '',
        'cors': '',
        'content_type': '',
        'cf_ray': '',
        'cf_cache': ''
    }

    for scheme in ['https', 'http']:
        try:
            url = f"{scheme}://{domain}/"
            resp = requests.head(url, timeout=6, allow_redirects=True,
                                headers={'User-Agent': 'Fangethee/1.0'})

            info['server'] = resp.headers.get('Server', '')
            info['x_powered_by'] = resp.headers.get('X-Powered-By', '')
            info['cors'] = resp.headers.get('Access-Control-Allow-Origin', '')
            info['content_type'] = resp.headers.get('Content-Type', '')
            info['cf_ray'] = resp.headers.get('CF-Ray', '')
            info['cf_cache'] = resp.headers.get('CF-Cache-Status', '')
            break

        except requests.exceptions.Timeout:
            continue
        except requests.exceptions.RequestException:
            continue
        except Exception:
            continue

    return info

# ── TECHNOLOGY 12: PLATFORM SCANNER ──────────────────────────────────────

def search_platforms(query):
    """
    Search GitHub and Reddit for piracy-related links.
    """
    results = {'github': [], 'reddit': []}

    # GitHub Code Search (Public API, no key needed)
    try:
        gh_url = f"https://api.github.com/search/code?q={query}+magnet+OR+torrent"
        gh_resp = requests.get(gh_url, timeout=10,
                               headers={'Accept': 'application/vnd.github.v3+json',
                                        'User-Agent': 'Fangethee/1.0'})
        if gh_resp.status_code == 200:
            results['github'] = [item['html_url'] for item in gh_resp.json().get('items', [])[:5]]
    except Exception as e:
        print(f"[!] GitHub search failed: {e}")

    # Reddit Search (Public JSON API)
    try:
        rd_url = f"https://www.reddit.com/search.json?q={query}+stream+OR+download&limit=5"
        rd_resp = requests.get(rd_url, timeout=10,
                               headers={'User-Agent': 'Fangethee/1.0'})
        if rd_resp.status_code == 200:
            results['reddit'] = [f"https://reddit.com{post['data']['permalink']}"
                                 for post in rd_resp.json().get('data', {}).get('children', [])]
    except Exception as e:
        print(f"[!] Reddit search failed: {e}")

    return results

# ── INFRASTRUCTURE ANALYSIS ──────────────────────────────────────────────

def analyze_infrastructure(domain):
    """
    Analyze a domain's infrastructure: Cloudflare status, hosting provider, abuse contacts.
    """
    ip = resolve_ip(domain)
    cf = is_cloudflare_ip(ip) if ip else False
    ns = get_nameservers(domain)
    cf_ns = any('cloudflare' in n for n in ns)
    headers = fingerprint_headers(domain)
    cf_header = bool(headers.get('cf_ray') or 'cloudflare' in headers.get('server', '').lower())
    is_cf = cf or cf_ns or cf_header

    hosting = ''
    if ip and not cf:
        try:
            w = whois.whois(ip)
            hosting = w.get('org', '') or w.get('description', '') or ''
            if isinstance(hosting, list):
                hosting = hosting[0] if hosting else ''
        except:
            pass

    abuse = get_abuse_contacts(domain)

    return {
        'ip': ip or 'Unknown',
        'cloudflare': is_cf,
        'cloudflare_method': 'IP' if cf else ('NS' if cf_ns else ('Headers' if cf_header else 'None')),
        'nameservers': ns[:3],
        'hosting': hosting[:100] if hosting else 'Unknown',
        'abuse_contacts': abuse
    }

# ── TECHNOLOGY 8: ATTRITION ENGINE ───────────────────────────────────────

def calculate_attrition(domain_count, operators_linked, takedowns_sent):
    """
    Calculate the economic impact on pirates.
    """
    cost_per_domain = 30  # Average monthly cost per pirate domain
    hours_per_setup = 3   # Average hours to re-establish

    return {
        'monthly_cost_to_pirates': domain_count * cost_per_domain,
        'hours_wasted_by_pirates': domain_count * hours_per_setup,
        'our_cost': round(takedowns_sent * 0.003, 3),
        'verdict': 'UNPROFITABLE' if (domain_count * cost_per_domain) > 2000 else 'MARGINAL'
    }

# ── API ROUTES ──────────────────────────────────────────────────────────

@app.route('/api/health')
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "ONLINE",
        "version": "1.0",
        "technologies": 8,
        "brevo_configured": bool(BREVO_API_KEY),
        "cloudflare_ips_loaded": len(CLOUDFLARE_IPS) > 0,
        "timestamp": time.time()
    })

@app.route('/api/hunt')
@rate_limit(max_requests=5, window_seconds=60)
def hunt():
    """Main hunt endpoint. Accepts 'title' query parameter."""
    query = request.args.get('title', '')

    # Sanitize input
    try:
        query = sanitize_query(query)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    start_time = time.time()

    # Step 1: Find domains via CRT.sh
    domains = hunt_crtsh(query)

    if not domains:
        return jsonify({
            "query": query,
            "domains_found": 0,
            "operators_linked": 0,
            "takedowns_sent": 0,
            "scan_time_seconds": round(time.time() - start_time, 2),
            "results": [],
            "platform_links": search_platforms(query),
            "attrition": {"verdict": "NO TARGETS"}
        })

    results = []
    favicon_groups = defaultdict(list)
    takedowns_sent = 0
    abuse_cache = set()

    # Step 2: Analyze each domain
    for domain in domains[:12]:
        # Gather intelligence
        fh = favicon_hash(domain)
        infra = analyze_infrastructure(domain)
        comments = extract_comments(domain)[:5]

        # Group by favicon hash (operator linking)
        if fh:
            favicon_groups[fh].append(domain)

        # Send takedown emails (if Brevo configured)
        for email in infra['abuse_contacts']:
            if email not in abuse_cache:
                abuse_cache.add(email)
                if BREVO_API_KEY:
                    send_takedown_email(email, domain)
                    takedowns_sent += 1

        # Build result entry
        results.append({
            'domain': domain,
            'favicon_hash': str(fh) if fh else None,
            'cloudflare': infra['cloudflare'],
            'hosting': infra['hosting'],
            'abuse_contacts': infra['abuse_contacts'],
            'comments_found': len(comments),
            'sample_comment': comments[0] if comments else None,
            'server_header': infra.get('server', ''),
            'ip': infra['ip']
        })

    # Step 3: Calculate metrics
    operators_linked = len([g for g in favicon_groups.values() if len(g) > 1])
    attrition = calculate_attrition(len(results), operators_linked, takedowns_sent)
    platforms = search_platforms(query)

    # Step 4: Return complete report
    return jsonify({
        "query": query,
        "domains_found": len(results),
        "operators_linked": operators_linked,
        "takedowns_sent": takedowns_sent,
        "scan_time_seconds": round(time.time() - start_time, 2),
        "results": results,
        "platform_links": platforms,
        "attrition": attrition
    })

@app.route('/api/takedown', methods=['POST'])
@rate_limit(max_requests=3, window_seconds=120)
def manual_takedown():
    """Manual takedown trigger for specific domain/email."""
    data = request.get_json(force=True) or {}
    domain = data.get('domain', '')
    email = data.get('email', '')

    if not domain or not email:
        return jsonify({"error": "domain and email required"}), 400

    success = send_takedown_email(email, domain)
    return jsonify({
        "domain": domain,
        "email": email,
        "sent": success
    })

# ── ERROR HANDLERS ──────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Endpoint not found"}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": "Internal server error"}), 500

# ── MAIN ────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    print("""
    ╔═══════════════════════════════════════════╗
    ║   FANGETHEE v1.0 — Backend Server        ║
    ║   8 Technologies Active                  ║
    ║   API: fangethee2.onrender.com           ║
    ╚═══════════════════════════════════════════╝
    """)
    app.run(host='0.0.0.0', port=5000, debug=False)