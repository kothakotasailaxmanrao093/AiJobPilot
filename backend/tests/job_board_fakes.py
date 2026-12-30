"""Fake job-board APIs (Greenhouse, Lever, Ashby, Workable, SmartRecruiters,
Recruitee) for tests. Nothing touches the network.

Tests set what each board returns, then sync and check the database.
"""

import json
from typing import Any

import httpx


def greenhouse_job(
    job_id: int, title: str, location: str = "Remote, India", **extra: Any
) -> dict[str, Any]:
    return {
        "id": job_id,
        "title": title,
        "company_name": "Acme",
        "absolute_url": f"https://job-boards.greenhouse.io/acme/jobs/{job_id}",
        "location": {"name": location},
        "departments": [{"id": 1, "name": "Engineering"}],
        "first_published": "2026-12-20T10:00:00-05:00",
        "updated_at": "2026-12-21T10:00:00-05:00",
        # Greenhouse sends HTML with its tags entity-escaped.
        "content": (
            "&lt;p&gt;Build &amp;amp; ship APIs.&lt;/p&gt;"
            "&lt;script&gt;alert(1)&lt;/script&gt;"
            "&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;li&gt;MongoDB&lt;/li&gt;&lt;/ul&gt;"
        ),
        **extra,
    }


def lever_posting(posting_id: str, title: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": posting_id,
        "text": title,
        "hostedUrl": f"https://jobs.lever.co/globex/{posting_id}",
        "applyUrl": f"https://jobs.lever.co/globex/{posting_id}/apply",
        "categories": {
            "location": "Bengaluru, India",
            "commitment": "Full-time",
            "team": "Platform",
        },
        "workplaceType": "hybrid",
        "createdAt": 1798000000000,
        "description": "<div>We run the platform.</div>",
        "lists": [{"text": "You will", "content": "<li>Own services</li><li>Be on call</li>"}],
        "additional": "<div>Equal opportunity employer.</div>",
        "salaryRange": {
            "min": 3000000,
            "max": 4500000,
            "currency": "INR",
            "interval": "per-year-salary",
        },
        **extra,
    }


def ashby_job(job_id: str, title: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": job_id,
        "title": title,
        "department": "Engineering",
        "team": "Platform",
        "employmentType": "FullTime",
        "location": "Bengaluru, India",
        "publishedAt": "2026-12-20T10:00:00.000+00:00",
        "isListed": True,
        "isRemote": False,
        "workplaceType": "Hybrid",
        "jobUrl": f"https://jobs.ashbyhq.com/initech/{job_id}",
        "applyUrl": f"https://jobs.ashbyhq.com/initech/{job_id}/application",
        "descriptionHtml": "<p>Build APIs in Python.</p>",
        "descriptionPlain": "Build APIs in Python.",
        "compensation": {
            "summaryComponents": [],
            "compensationTiers": [
                {
                    "components": [
                        {"compensationType": "EquityCashValue", "interval": "1 YEAR",
                         "currencyCode": "USD", "minValue": None, "maxValue": None},
                        {"compensationType": "Salary", "interval": "1 YEAR",
                         "currencyCode": "INR", "minValue": 3000000, "maxValue": 4000000},
                    ]
                }
            ],
        },
        **extra,
    }  # fmt: skip


def workable_job(shortcode: str, title: str, **extra: Any) -> dict[str, Any]:
    return {
        "title": title,
        "shortcode": shortcode,
        "employment_type": "Full-time",
        "telecommuting": True,
        "department": "Research",
        "url": f"https://apply.workable.com/j/{shortcode}",
        "application_url": f"https://apply.workable.com/j/{shortcode}/apply",
        "published_on": "2026-12-19",
        "created_at": "2026-12-18",
        "country": "India",
        "city": "Pune",
        "state": "Maharashtra",
        "locations": [{"country": "India", "countryCode": "IN", "city": "Pune",
                       "region": "Maharashtra", "hidden": False}],
        "description": "<p>Train models.</p><ul><li>PyTorch</li></ul>",
        **extra,
    }  # fmt: skip


def smartrecruiters_posting(posting_id: str, title: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": posting_id,
        "name": title,
        "company": {"identifier": "Umbrella", "name": "Umbrella Corp"},
        "releasedDate": "2026-12-21T09:00:00.000Z",
        "location": {"city": "Hyderabad", "region": "", "country": "in", "remote": False,
                     "hybrid": True, "fullLocation": "Hyderabad, , India"},
        "function": {"id": "engineering", "label": "Engineering"},
        "experienceLevel": {"id": "mid_senior_level", "label": "Mid-Senior Level"},
        "typeOfEmployment": {"id": "permanent", "label": "Full-time"},
        **extra,
    }  # fmt: skip


def smartrecruiters_detail(posting_id: str) -> dict[str, Any]:
    return {
        "id": posting_id,
        "postingUrl": f"https://jobs.smartrecruiters.com/Umbrella/{posting_id}-role",
        "jobAd": {
            "sections": {
                "companyDescription": {"title": "Company Description", "text": "<p>We make.</p>"},
                "jobDescription": {"title": "Job Description", "text": "<p>Run Kafka.</p>"},
                "qualifications": {"title": "Qualifications", "text": "<ul><li>Java</li></ul>"},
                "additionalInformation": {"title": "Additional Information", "text": ""},
            }
        },
    }


def recruitee_offer(offer_id: int, title: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": offer_id,
        "title": title,
        "slug": f"offer-{offer_id}",
        "company_name": "Hooli",
        "location": "Amsterdam, North Holland, Netherlands",
        "remote": False,
        "hybrid": False,
        "on_site": True,
        "employment_type_code": "fulltime_permanent",
        "department": "Finance",
        "careers_url": f"https://hooli.recruitee.com/o/offer-{offer_id}",
        "careers_apply_url": f"https://hooli.recruitee.com/o/offer-{offer_id}/c/new",
        "published_at": "2026-12-15 10:26:39 UTC",
        "updated_at": "2026-12-18 16:00:57 UTC",
        "description": "<p>Close the books.</p>",
        "requirements": "<ul><li>Excel</li></ul>",
        "salary": {"min": "50000", "max": 70000, "period": "year", "currency": "eur"},
        **extra,
    }


class FakeJobBoards:
    """Holds each board's current response; serves them through httpx.MockTransport."""

    def __init__(self) -> None:
        self.greenhouse: dict[str, Any] = {}
        self.lever: dict[str, Any] = {}
        self.ashby: dict[str, Any] = {}
        self.workable: dict[str, Any] = {}
        # SmartRecruiters: token -> list of postings (served in pages of `limit`).
        self.smartrecruiters: dict[str, Any] = {}
        # Posting id -> detail document; a missing id answers 404.
        self.smartrecruiters_details: dict[str, Any] = {}
        self.recruitee: dict[str, Any] = {}
        # Adzuna: one list of results answers every search (pages beyond 1 are empty).
        self.adzuna_results: list[dict[str, Any]] | None = None
        # Himalayas: search text ("" = no search) -> jobs; page 1 only, other pages empty.
        self.himalayas: dict[str, list[dict[str, Any]]] = {}
        # Jobicy: region -> jobs (one page each).
        self.jobicy: dict[str, list[dict[str, Any]]] = {}
        self.requests: list[str] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(str(request.url))
        if request.url.host == "boards-api.greenhouse.io":
            token = request.url.path.split("/")[3]
            board = self.greenhouse.get(token)
        elif request.url.host == "api.lever.co":
            token = request.url.path.split("/")[3]
            board = self.lever.get(token)
        elif request.url.host == "api.ashbyhq.com":
            board = self.ashby.get(request.url.path.split("/")[3])
        elif request.url.host == "apply.workable.com":
            board = self.workable.get(request.url.path.split("/")[5])
        elif request.url.host == "api.smartrecruiters.com":
            board = self._smartrecruiters(request)
        elif request.url.host == "api.adzuna.com":
            page = int(request.url.path.rsplit("/", 1)[1])
            results = self.adzuna_results
            if results is None:
                board = None
            else:
                board = {"count": len(results), "results": results if page == 1 else []}
        elif request.url.host == "himalayas.app":
            page = int(request.url.params.get("page", "1"))
            found = self.himalayas.get(request.url.params.get("q", ""), [])
            board = {"totalCount": len(found), "jobs": found if page == 1 else []}
        elif request.url.host == "jobicy.com":
            found = self.jobicy.get(request.url.params.get("geo", ""), [])
            board = {"success": True, "hasMore": False, "nextCursor": None, "jobs": found}
        elif request.url.host.endswith(".recruitee.com"):
            board = self.recruitee.get(request.url.host.removesuffix(".recruitee.com"))
        else:
            raise AssertionError(f"unexpected host {request.url.host}")
        if board is None:
            return httpx.Response(404, json={"error": "not found"})
        if isinstance(board, Exception):
            raise board
        if isinstance(board, httpx.Response):
            return board
        return httpx.Response(200, content=json.dumps(board).encode())

    def _smartrecruiters(self, request: httpx.Request) -> Any:
        # /v1/companies/{token}/postings[/{id}]
        parts = request.url.path.split("/")
        if len(parts) == 6:
            return self.smartrecruiters_details.get(parts[5])
        postings = self.smartrecruiters.get(parts[3])
        if not isinstance(postings, list):
            return postings
        limit = int(request.url.params.get("limit", "100"))
        offset = int(request.url.params.get("offset", "0"))
        return {
            "offset": offset,
            "limit": limit,
            "totalFound": len(postings),
            "content": postings[offset : offset + limit],
        }


def adzuna_result(
    job_id: str, title: str, company: str = "Wayne Enterprises", **extra: Any
) -> dict[str, Any]:
    return {
        "id": job_id,
        "title": title,
        "company": {"display_name": company},
        "location": {"display_name": "Bengaluru, Karnataka", "area": ["India", "Karnataka"]},
        "description": "We need <strong>Python</strong> and MongoDB skills…",
        "redirect_url": f"https://www.adzuna.in/details/{job_id}",
        "created": "2026-12-26T08:00:00Z",
        "contract_time": "full_time",
        "contract_type": "permanent",
        "category": {"label": "IT Jobs", "tag": "it-jobs"},
        "salary_min": 1800000,
        "salary_max": 2400000,
        "salary_is_predicted": "0",
        **extra,
    }


def himalayas_job(
    slug: str, title: str, company: str = "Wayne Enterprises", **extra: Any
) -> dict[str, Any]:
    """A Himalayas search result, in the shape of the live API (checked 2026-12-28)."""
    link = f"https://himalayas.app/companies/{company.lower().replace(' ', '-')}/jobs/{slug}"
    return {
        "guid": link,
        "title": title,
        "companyName": company,
        "employmentType": "Full Time",
        "minSalary": "1200000",
        "maxSalary": "1800000",
        "salaryPeriod": "annual",
        "currency": "INR",
        "locationRestrictions": ["India"],
        "parentCategories": ["Engineering"],
        "description": "<p>We need <strong>Python</strong> and MongoDB.</p>",
        "pubDate": "1798427896",
        "expiryDate": "1903611896",
        "applicationLink": link,
        **extra,
    }


def jobicy_job(
    job_id: str, title: str, company: str = "Acme Remote", **extra: Any
) -> dict[str, Any]:
    """A Jobicy API job, in the shape of the live API (checked 2026-12-28)."""
    return {
        "id": job_id,
        "url": f"https://jobicy.com/jobs/{job_id}-{title.lower().replace(' ', '-')}",
        "jobTitle": title,
        "companyName": company,
        "jobIndustry": ["Software Engineering"],
        "jobType": ["Full-Time"],
        "jobGeo": "India",
        "jobDescription": "<p>Kafka and <b>Java</b>.</p>",
        "pubDate": "2026-12-28T08:52:31+00:00",
        "expiryDate": "2030-01-27T23:59:59+00:00",
        "salaryMin": "40000",
        "salaryMax": "60000",
        "salaryCurrency": "USD",
        "salaryPeriod": "yearly",
        **extra,
    }
