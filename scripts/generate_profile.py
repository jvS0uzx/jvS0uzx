#!/usr/bin/env python3
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

import render

LOGIN = os.environ.get("GITHUB_LOGIN", "jvS0uzx")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
CI_WORKFLOW = "ci.yml"

CONTRIBUTIONS_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
      restrictedContributionsCount
      commitContributionsByRepository(maxRepositories: 100) { repository { isPrivate } contributions { totalCount } }
      issueContributionsByRepository(maxRepositories: 100) { repository { isPrivate } contributions { totalCount } }
      pullRequestContributionsByRepository(maxRepositories: 100) { repository { isPrivate } contributions { totalCount } }
      pullRequestReviewContributionsByRepository(maxRepositories: 100) { repository { isPrivate } contributions { totalCount } }
      repositoryContributions(first: 100) { nodes { repository { isPrivate } } }
    }
  }
}"""


def request(url, data=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"{LOGIN}-profile-assets"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def api(path):
    return json.loads(request(f"https://api.github.com/{path}"))


def graphql(query, **variables):
    payload = json.loads(request("https://api.github.com/graphql", json.dumps({"query": query, "variables": variables}).encode()))
    if payload.get("errors"):
        raise RuntimeError(f"GitHub GraphQL error: {payload['errors'][0]['message']}")
    return payload["data"]


def latest_release(full_name):
    try:
        return api(f"repos/{full_name}/releases/latest")["tag_name"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def last_ci(full_name, branch):
    # Filtrar pelo workflow de CI: o último run da main costuma ser do Dependabot.
    try:
        runs = api(f"repos/{full_name}/actions/workflows/{CI_WORKFLOW}/runs?branch={branch}&status=completed&per_page=1")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    return runs["workflow_runs"][0]["conclusion"] if runs["workflow_runs"] else None


def fetch_projects():
    projects = {}
    for name in render.REPOS:
        full_name = f"{LOGIN}/{name}"
        repo = api(f"repos/{full_name}")
        projects[name] = {
            "release": latest_release(full_name),
            "ci": last_ci(full_name, repo["default_branch"]),
            "pushed_at": repo["pushed_at"],
        }
    return projects


# Com o GITHUB_TOKEN do Actions, o que é privado chega como restrictedContributionsCount; com um token
# pessoal, chega por repositório. Somar as duas formas dá o mesmo número nos dois casos.
def fetch_calendar():
    c = graphql(CONTRIBUTIONS_QUERY, login=LOGIN)["user"]["contributionsCollection"]
    weeks = c["contributionCalendar"]["weeks"]
    private = c["restrictedContributionsCount"]
    for key in ("commit", "issue", "pullRequest", "pullRequestReview"):
        private += sum(e["contributions"]["totalCount"] for e in c[f"{key}ContributionsByRepository"]
                       if e["repository"]["isPrivate"])
    private += sum(1 for n in c["repositoryContributions"]["nodes"] if n["repository"]["isPrivate"])
    return {
        "start": weeks[0]["contributionDays"][0]["date"],
        "weeks": [[d["contributionCount"] for d in w["contributionDays"]] for w in weeks],
        "private": private,
    }


def main(out_dir, now):
    assets = render.all_assets(fetch_projects(), fetch_calendar(), now)
    os.makedirs(out_dir, exist_ok=True)
    for name, svg in assets.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"wrote {out_dir}/{name}")


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN ausente: a API GraphQL exige autenticação")
    main(os.environ.get("OUT_DIR", "assets"), datetime.now(timezone.utc))
