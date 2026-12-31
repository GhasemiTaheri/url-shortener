import http from "k6/http";
import {check} from "k6";
import {htmlReport} from "https://raw.githubusercontent.com/benc-uk/k6-reporter/main/dist/bundle.js";
import {textSummary} from "https://jslib.k6.io/k6-summary/0.0.1/index.js";

const baseUrl = (__ENV.BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const duration = __ENV.TEST_DURATION || "2m";
const preAllocatedVUs = Number(__ENV.PREALLOCATED_VUS || 20);
const maxVUs = Number(__ENV.MAX_VUS || 100);

const rates = {
    shorten: Number(__ENV.SHORTEN_RPS || 10),
    stats: Number(__ENV.STATS_RPS || 50),
    redirect: Number(__ENV.REDIRECT_RPS || 50),
};

export const options = {
    scenarios: {
        shorten: {
            executor: "constant-arrival-rate",
            rate: rates.shorten,
            timeUnit: "1s",
            duration,
            preAllocatedVUs,
            maxVUs,
            exec: "shorten",
            tags: {endpoint: "shorten"},
        },
        stats: {
            executor: "constant-arrival-rate",
            rate: rates.stats,
            timeUnit: "1s",
            duration,
            preAllocatedVUs,
            maxVUs,
            exec: "stats",
            tags: {endpoint: "stats"},
        },
        redirect: {
            executor: "constant-arrival-rate",
            rate: rates.redirect,
            timeUnit: "1s",
            duration,
            preAllocatedVUs,
            maxVUs,
            exec: "redirect",
            tags: {endpoint: "redirect"},
        },
    },
    thresholds: {
        "http_req_failed{endpoint:shorten}": ["rate<0.01"],
        "http_req_failed{endpoint:stats}": ["rate<0.01"],
        "http_req_failed{endpoint:redirect}": ["rate<0.01"],
        "http_req_duration{endpoint:shorten}": ["p(95)<1000"],
        "http_req_duration{endpoint:stats}": ["p(95)<500"],
        "http_req_duration{endpoint:redirect}": ["p(95)<500"],
    },
};

export function setup() {
    const response = http.post(
        `${baseUrl}/shorten`,
        JSON.stringify({long_url: `${__ENV.SEED_URL || "https://example.com"}/k6-seed`}),
        {headers: {"Content-Type": "application/json"}, tags: {endpoint: "setup"}},
    );

    check(response, {"seed URL created or returned": (res) => res.status === 201});
    if (response.status !== 201) {
        throw new Error(`Could not create seed URL: ${response.status} ${response.body}`);
    }

    return {shortCode: response.json("short_code")};
}

export function shorten() {
    const uniqueUrl = `https://loadtest.invalid/${__VU}/${__ITER}/${Date.now()}`;
    const response = http.post(
        `${baseUrl}/shorten`,
        JSON.stringify({long_url: uniqueUrl}),
        {headers: {"Content-Type": "application/json"}},
    );
    check(response, {"shorten returns 201": (res) => res.status === 201});
}

export function stats(data) {
    const response = http.get(`${baseUrl}/stats/${data.shortCode}`);
    check(response, {"stats returns 200": (res) => res.status === 200});
}

export function redirect(data) {
    const response = http.get(`${baseUrl}/${data.shortCode}`, {
        redirects: 0,
    });
    check(response, {
        "redirect returns 307": (res) => res.status === 307,
    });
}

export function handleSummary(data) {
    return {
        "loadtest/results.html": htmlReport(data),
        stdout: textSummary(data, {indent: " ", enableColors: true}),
    };
}
