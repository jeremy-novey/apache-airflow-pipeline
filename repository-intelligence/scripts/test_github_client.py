
import logging

from include.repository_intelligence.github_client import (
    GitHubClient,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s | %(message)s",
)

client = GitHubClient("apache/airflow")

repository = client.get_repository()
issues = client.get_issues()
pull_requests = client.get_pull_requests()
comments = client.get_comments()

print("\nREPOSITORY OVERVIEW")
print("-" * 50)
print(f"Repository: {repository['full_name']}")
print(f"Stars: {repository['stargazers_count']}")
print(f"Forks: {repository['forks_count']}")

print("\nINGESTION SUMMARY")
print("-" * 50)
print(f"Issues retrieved: {len(issues)}")
print(f"Pull requests retrieved: {len(pull_requests)}")
print(f"Comments retrieved: {len(comments)}")

print("\nRECENTLY UPDATED ISSUES")
print("-" * 50)

for issue in issues[:5]:
    print(f"#{issue['number']}: {issue['title']}")
    print(f"  State: {issue['state']}")
    print(f"  Comments: {issue['comments']}")
    print(f"  Updated: {issue['updated_at']}")
    print()
