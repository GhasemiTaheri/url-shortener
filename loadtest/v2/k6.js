import http from "k6/http";
import {check} from "k6";
import {htmlReport} from "https://raw.githubusercontent.com/benc-uk/k6-reporter/main/dist/bundle.js";
import {textSummary} from "https://jslib.k6.io/k6-summary/0.0.1/index.js";

const baseUrl = (__ENV.BASE_URL || "http://127.0.0.1:80").replace(/\/$/, "");
const category = __ENV.TEST_CATEGORY || "mixed";
const duration = __ENV.TEST_DURATION || "2m";
const targetRps = Number(__ENV.RAMP_TO_RPS || __ENV.TARGET_RPS || 200);
const preAllocatedVUs = Number(__ENV.PREALLOCATED_VUS || 100);
const maxVUs = Number(__ENV.MAX_VUS || 500);
const rampDuration = __ENV.RAMP_DURATION || duration;
const rampTraffic = Number(__ENV.RAMP_TO_RPS || 0) > 0;
const categoryDir = __ENV.RESULT_DIR || `loadtest/v2/${category}`;

if (!["read-only", "write-only", "mixed"].includes(category)) {
    throw new Error(`Unsupported TEST_CATEGORY: ${category}`);
}

const rates = category === "read-only"
    ? {shorten: 0, stats: targetRps / 2, redirect: targetRps / 2}
    : category === "write-only"
        ? {shorten: targetRps, stats: 0, redirect: 0}
        : {
            shorten: Number(__ENV.SHORTEN_RPS || targetRps * 0.09),
            stats: Number(__ENV.STATS_RPS || targetRps * 0.455),
            redirect: Number(__ENV.REDIRECT_RPS || targetRps * 0.455),
        };

function scenario(name, rate, exec) {
    if (rampTraffic) {
        return {
            executor: "ramping-arrival-rate",
            startRate: 0,
            timeUnit: "1s",
            stages: [{target: rate, duration: rampDuration}],
            preAllocatedVUs,
            maxVUs,
            exec,
            tags: {category, endpoint: name},
        };
    }

    return {
        executor: "constant-arrival-rate",
        rate,
        timeUnit: "1s",
        duration,
        preAllocatedVUs,
        maxVUs,
        exec,
        tags: {category, endpoint: name},
    };
}

const scenarios = {};
if (rates.shorten > 0) scenarios.shorten = scenario("shorten", rates.shorten, "shorten");
if (rates.stats > 0) scenarios.stats = scenario("stats", rates.stats, "stats");
if (rates.redirect > 0) scenarios.redirect = scenario("redirect", rates.redirect, "redirect");

export const options = {
    scenarios,
    thresholds: {
        "http_req_failed": ["rate<0.01"],
        "http_req_duration{endpoint:shorten}": ["p(95)<1000"],
        "http_req_duration{endpoint:stats}": ["p(95)<500"],
        "http_req_duration{endpoint:redirect}": ["p(95)<500"],
    },
};

export function setup() {
    const response = http.post(
        `${baseUrl}/shorten`,
        JSON.stringify({long_url: `${__ENV.SEED_URL || "https://example.com"}/k6-${category}`}),
        {headers: {"Content-Type": "application/json"}, tags: {category, endpoint: "setup"}},
    );

    check(response, {"seed URL created or returned": (res) => res.status === 201});
    if (response.status !== 201) {
        throw new Error(`Could not create seed URL: ${response.status} ${response.body}`);
    }

    return {shortCode: response.json("short_code")};
}

export function shorten() {
    const uniqueUrl = `https://loadtest.invalid/${category}/${__VU}/${__ITER}/${Date.now()}`;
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
    const response = http.get(`${baseUrl}/${data.shortCode}`, {redirects: 0});
    check(response, {"redirect returns 307": (res) => res.status === 307});
}

export function handleSummary(data) {
    return {
        [`${categoryDir}/results.html`]: htmlReport(data),
        stdout: textSummary(data, {indent: " ", enableColors: true}),
    };
}
