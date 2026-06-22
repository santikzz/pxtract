#!/usr/bin/env python3

import argparse
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from dotenv import load_dotenv
from tqdm import tqdm

load_dotenv()

API = "https://api.github.com"
EMAIL_RE = re.compile(r"^From:\s*(.*?)\s*<([^>]+)>", re.MULTILINE)
NOREPLY_RE = re.compile(r"noreply", re.IGNORECASE)

class GitHub:
    def __init__(self, token=None):
        self.session = requests.Session()
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:124.0) Gecko/20100101 Firefox/124.0"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.session.headers.update(headers)

    def paginate(self, url, params=None):
        params = dict(params or {})
        params["per_page"] = 100
        while url:
            r = self.session.get(url, params=params)
            self._check(r)
            yield from r.json()
            url = r.links.get("next", {}).get("url")
            params = None

    def get_patch(self, repo, sha):
        url = f"https://github.com/{repo}/commit/{sha}.patch"
        r = self.session.get(url)
        if r.status_code == 404:
            return None
        self._check(r)
        return r.text

    def _check(self, r):
        if r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0":
            reset = r.headers.get("X-RateLimit-Reset", "?")
            sys.exit(f"\n[!] github rate limit hit. reset epoch={reset}. set GITHUB_TOKEN env for 5000/hr.")
        if r.status_code == 404:
            return
        r.raise_for_status()

def list_repos(gh, username):
    repos = []
    for repo in gh.paginate(f"{API}/users/{username}/repos", {"type": "owner", "sort": "updated"}):
        if not repo.get("fork"):
            repos.append(repo["full_name"])
    return repos

def list_commit_shas(gh, repo):
    shas = set()
    for branch in gh.paginate(f"{API}/repos/{repo}/branches"):
        sha = branch["commit"]["sha"]
        for commit in gh.paginate(f"{API}/repos/{repo}/commits", {"sha": sha}):
            shas.add(commit["sha"])
    return shas

def extract_from_patch(text):
    for name, email in EMAIL_RE.findall(text):
        yield name, email

def main():
    p = argparse.ArgumentParser(description="extract emails from github commit patches")
    p.add_argument("-u", "--username", required=True, help="github username")
    p.add_argument("-o", "--output", help="output txt file")
    p.add_argument("-t", "--threads", type=int, default=10, help="thread count (default 10)")
    p.add_argument("--include-noreply", action="store_true", help="keep github noreply emails")
    args = p.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("[!] no GITHUB_TOKEN env set. unauthenticated limit = 60 req/hr (will fail fast on big profiles).")
        print("    create token: https://github.com/settings/tokens (no scopes needed for public)\n")

    gh = GitHub(token)

    print(f"[*] fetching repos for {args.username} ...")
    repos = list_repos(gh, args.username)
    if not repos:
        sys.exit("[!] no repos found (user not exist, no public repos, or rate limited).")
    print(f"[*] {len(repos)} repos found. collecting commits ...")

    # repo -> set(sha)
    repo_commits = {}
    total_commits = 0
    for repo in tqdm(repos, desc="repos", unit="repo"):
        try:
            shas = list_commit_shas(gh, repo)
        except requests.HTTPError as e:
            tqdm.write(f"[!] skip {repo}: {e}")
            continue
        repo_commits[repo] = shas
        total_commits += len(shas)

    if total_commits == 0:
        sys.exit("[!] no commits found.")
    print(f"[*] {total_commits} unique commits. fetching patches with {args.threads} threads ...\n")

    found = {}  # email -> (name, first source url)
    lock = threading.Lock()

    def work(repo, sha):
        text = gh.get_patch(repo, sha)
        if not text:
            return
        url = f"https://github.com/{repo}/commit/{sha}.patch"
        for name, email in extract_from_patch(text):
            if not args.include_noreply and NOREPLY_RE.search(email):
                continue
            with lock:
                if email not in found:
                    found[email] = (name, url)
                    tqdm.write(f"  [+] {email}  ({name})  <- {url}")

    jobs = [(repo, sha) for repo, shas in repo_commits.items() for sha in shas]
    with ThreadPoolExecutor(max_workers=args.threads) as ex:
        futures = [ex.submit(work, repo, sha) for repo, sha in jobs]
        for _ in tqdm(as_completed(futures), total=len(futures), desc="patches", unit="commit"):
            pass

    print(f"\n[*] done. {len(found)} unique emails found:\n")
    lines = []
    for email, (name, url) in sorted(found.items()):
        line = f"{email}\t{name}\t{url}"
        print(line)
        lines.append(line)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"\n[*] saved {len(lines)} emails to {args.output}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\n[!] interrupted.")