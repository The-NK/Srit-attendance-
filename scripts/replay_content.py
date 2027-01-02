"""Reconstructed content for the full-path replay of a circuit breaker case study.

The sources and the first planning answer come from the recorded live9e run. The corrected
analysis and code come from tests/fixtures/live9e_aligned.json. All prose was written for this replay.
"""

import copy
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
CASE = json.loads((FIXTURES / "live9e_code_recovery.json").read_text(encoding="utf-8"))
TOPIC = CASE["topic"]

ALIGNED = json.loads((FIXTURES / "live9e_aligned.json").read_text(encoding="utf-8"))
ASSUMPTIONS = ALIGNED["analysis"]["assumptions"]
CORRECTED_CODE = ALIGNED["code"]["source"]
VARIANTS = {f"CODE-{i:02d}": src for i, src in enumerate([CASE["answer"]["code"]["source"]] + CASE["repairs"])}


def corrected_spec():
    return copy.deepcopy(ALIGNED["analysis"])


def code(source=CORRECTED_CODE):
    return {"language": "Python", "source": source}


def aligned_reply():
    return copy.deepcopy(ALIGNED)


def control_answer():
    answer = copy.deepcopy(CASE["answer"])
    answer.update(
        researchQuestion="How does the circuit breaker pattern isolate a failing dependency, and what share of "
                         "offered requests succeeds in an illustrative accumulated-failure model?",
        objectives=["Define the states and transitions of the circuit breaker pattern.",
                    "Describe how circuit breakers are placed in microservice systems.",
                    "Compute the successful share of offered requests for an illustrative breaker."],
        method="A descriptive review of the breaker state machine, an executable example and an illustrative "
               "calculation of the mean cycle of an accumulated-failure breaker.",
        analysis=corrected_spec(), code=code())
    for row in answer["sections"]:
        if row["id"] == "5.0":
            row.update(heading="Illustrative Cycle Results",
                       objective="Interpret the computed share of offered requests that succeed.")
    return answer


# Cited paraphrases: sentence -> (citation, exact supporting excerpt)
CITED = {
    "Once the error percentage passes its threshold, the circuit breaker moves from the closed state to the open state [1].":
        (1, "if the error percentage exceeds the threshold error percentage; then the circuit-breaker transitions from closed to open"),
    "While the circuit breaker is open, it short-circuits all requests made against it [1].":
        (1, "while it is open, it short-circuits all requests made against that circuit-breaker"),
    "After some time, a single request is let through in the half-open state [1].":
        (1, "After some amount of time, the next single request is let through (this is the half-open state)."),
    "A failed probe returns the circuit breaker to the open state for the duration of the sleep window [1].":
        (1, "If the request fails, the circuit-breaker returns to the open state for the duration of the sleep window."),
    "The pattern is structural because it leaves the operations offered by services unchanged [1].":
        (1, "It is interesting that it is structural, in the sense that they do not change the operations that services offer."),
    "Adopting the pattern also makes microservice architectures more complicated [1].":
        (1, "However, their adoption also makes MSAs more complicated, and they influence the communication structures that will be enacted in a system."),
    "Resilience is an important issue when a microservices architecture is implemented [2].":
        (2, "Resilience is one of the important issues in the implementation of microservices architecture, and to handle it, various approaches and solutions are available."),
    "Circuit breakers are widely implemented as a library or as a pattern embedded in service and client modules [2].":
        (2, "A circuit breaker is a solution to handle failure in microservices and is now widely implemented both as a library and as a pattern embedded in the service and client modules."),
    "A systematic mapping study grouped circuit breaker research into concept, strategy, management, implementation and products [2].":
        (2, "The result shows that there are five categories of research subjects which are concept, strategy, management, implementation, and products."),
    "The authors of that mapping study propose exploring a proxy circuit breaker [2].":
        (2, "After exploring each category, we can propose the opportunity in enhancing the use of circuit breaker in microservices architecture, by explore the potential implementation of proxy circuit breaker."),
    "One study aims to raise fault tolerance by adjusting the size of the sliding data collection window to traffic fluctuations [3].":
        (3, "The goal of the work is to increase the fault tolerance of a microservice by dynamically adjusting the sliding data collection window size, enabling the context to adapt to current traffic fluctuations."),
    "In that proposed model, the algorithm adapts the window size using current load calculations and exponential smoothing [3].":
        (3, "The algorithm periodically calculates and adapts the size of the sliding data collection window to traffic fluctuations in the system, based on current load calculations and exponential smoothing, as described in the proposed model."),
    "Fault-tolerance patterns directly affect synchronous communication between services [3].":
        (3, "The primary attention is on fault-tolerance patterns that directly affect synchronous communication between services."),
}
C = list(CITED)


def S(text):
    return [" ".join(line.split()) for line in text.strip().splitlines()]


PROSE = {
    "Introduction": [C[6]] + S("""
Microservice applications split one business process across many small services that call each other over a network.
A single user action can therefore depend on a chain of remote calls before any answer comes back.
When one service in that chain slows down or stops answering, its callers keep waiting and hold threads and connections.
Those waiting callers then run short of resources, and the original fault spreads upstream through the application.
Engineers call this spread a cascading failure, because each exhausted caller becomes a failing dependency for the next.
The circuit breaker pattern borrows its name from the electrical device that disconnects a circuit under fault conditions.
In software the breaker wraps calls to a dependency and watches the outcome of recent requests.
After enough failures it stops forwarding traffic for a while and answers callers immediately with an error or a fallback.
This quick refusal protects the caller from waiting and gives the struggling dependency time to recover.
The same mechanism has a cost, since requests refused during the pause fail even if the dependency has already recovered.
Choosing when to trip and how long to wait is thus a trade-off between protection and lost service.
This case study examines that trade-off through the state machine, an executable example and an illustrative calculation.
The calculation describes one simplified breaker and is meant for teaching rather than for sizing a production system.
"""),
    "Background": [C[0], C[1], C[2], C[3]] + S("""
A circuit breaker is commonly described as a state machine with closed, open and half-open states.
In the closed state the breaker forwards calls normally and records whether each call succeeded or failed.
Implementations differ in how they count failures, using a running total, a run of consecutive errors or an error ratio.
The threshold decides how much evidence of trouble the breaker needs before it interrupts traffic.
In the open state the caller receives a local refusal without contacting the dependency.
A timer started at the moment of tripping determines how long that refusal lasts.
The half-open state acts as a cautious trial in which a limited amount of traffic tests the dependency again.
A successful trial closes the breaker and clears the failure record so that counting starts afresh.
Keeping the old record after recovery would let one isolated failure trip the breaker again.
Figure 1 places the breaker between a calling service and the dependency it protects.
The breaker sits on the call path, so its own bookkeeping must stay cheap compared with the remote call.
Each dependency usually has its own breaker, which keeps a fault in one backend from blocking calls to another.
"""),
    "Case study overview": [C[7], C[8]] + S("""
In the program below the test script sets the half-open state directly, standing in for an external timer.
The hypothetical case considered here is a checkout service that calls a remote inventory service for each order.
If the inventory service fails often, checkout workers spend their time on calls that are unlikely to succeed.
A library breaker inside the checkout process keeps its counters in local memory and needs no extra network hop.
A separate breaker for each checkout instance can reach a different state from its neighbours at the same moment.
Placing the breaker in a shared proxy centralises that state but adds another component to operate.
"""),
    "Objective": S("""
The objective of this case study is to explain how a breaker isolates a failing dependency and to quantify its effect in one model.
The first aim is to describe the transitions among the closed, open and half-open states.
The second aim is to express those transitions in a short program whose assertions check the expected behaviour.
The third aim is to compute how long the breaker stays closed and what share of offered requests succeeds.
Figure 2 shows the order in which these aims are pursued.
Together these aims connect the qualitative description of the pattern with a checkable numerical account.
"""),
    "Scope": [C[10]] + S("""
The scope is limited to synchronous calls between one caller and one dependency.
The model counts accumulated failures and does not represent an adaptive window or a consecutive-failure rule.
Retries, queues, load balancing and shared state across instances are outside the scope.
The inputs are illustrative choices, so the results carry no claim about any deployed system.
Asynchronous messaging and batch processing are also left aside because their failure signals arrive differently.
"""),
    "Methodology": S("""
The method combines an executable state machine with a mean-value calculation that uses the same trip rule.
The program receives the outcome of a call and the breaker state, and returns a status word.
Failures accumulate in a counter, and the breaker opens when that counter reaches the configured threshold.
While open, calls are refused without changing any state.
The test script moves the breaker to half-open in place of an external timer, and a successful probe clears the counter.
The calculation divides the threshold by the expected failure rate to obtain the mean closed interval.
Adding the sleep interval gives the mean cycle, and the successful share discounts failures inside the closed interval.
Each call performs a fixed number of comparisons and updates, so time and memory per breaker are constant.
"""),
    "Results & Benefits": S("""
Under the illustrative inputs the closed interval is very short compared with the sleep interval.
The reason is that a high arrival rate combined with frequent failures fills the counter almost at once.
Most of each cycle is therefore spent in the open state, where arriving requests are refused locally.
Only the requests admitted during the closed interval have any chance of success, and half of those fail by assumption.
The share of time spent closed is consequently larger than the share of offered requests that succeed.
Reporting the closed-time fraction as if it were a success rate would overstate what callers receive.
The assertions in the program check admission, tripping, refusal during the pause and recovery with a cleared counter.
A longer sleep interval would lengthen the cycle and lower the successful share if all other inputs stayed fixed.
A higher threshold would lengthen the closed interval in proportion and let more requests through before tripping.
These relations follow from the formulas and hold only inside the stated assumptions.
The main benefit visible in the model is that refused requests place no load on the failing dependency.
Refusing locally also frees the caller's threads at once instead of holding them until a remote call times out.
That relief gives operators or automatic recovery a quiet period in which the dependency can stabilise.
The probe mechanism then restores traffic without a person resetting the breaker by hand.
Figure 3 contrasts calls made with and without a breaker on the same path.
The benefit is protection of resources, and the model does not show any increase in successful requests.
"""),
    "Challenges & Solutions": [C[5], C[11]] + S("""
Choosing a threshold is difficult because a low value trips on brief glitches and a high value reacts late.
Teams can reduce this risk by tuning thresholds per dependency and reviewing trip events in their logs.
A burst of traffic released right after recovery can overload a dependency that has only just returned.
Limiting the number of probe calls and ramping traffic gradually helps to soften that burst.
An open circuit that nobody notices can hide an outage for a long time behind fallback answers.
Showing breaker state on dashboards and alerting on long open periods addresses that blind spot.
"""),
    "Conclusion": S("""
The circuit breaker isolates a failing dependency by refusing calls locally and testing recovery with a limited probe.
In the illustrative model most of each cycle is spent open, so only a small share of offered requests succeeds.
That outcome reflects the chosen inputs and the accumulated-failure rule rather than the behaviour of breakers in general.
Applying the pattern in practice would require traffic data from the real service and careful tuning of each threshold.
The executable example and the calculation share one trip rule, which keeps the two views consistent.
Clearing the failure count on recovery proved necessary for the breaker to start each new cycle cleanly.
For the hypothetical checkout service, the pattern mainly buys time and protects caller resources during an outage.
"""),
}

SPARE = S("""
Operators often expose the breaker state on a dashboard so that an open circuit is noticed quickly.
A fallback response, such as a cached value, lets the caller degrade gracefully while the circuit is open.
Logging the reason for each trip helps engineers separate network faults from errors inside the dependency.
Client errors caused by malformed requests are usually excluded from the failure count.
A separate limit on concurrent calls, known as a bulkhead, complements the breaker by capping resource use.
Timeouts on each call supply the failure signal that the breaker counts when a dependency stops responding.
Alerting on frequent transitions between states can reveal a dependency that is unstable but not fully down.
Configuration of the breaker is best kept outside the code so that it can be adjusted during an incident.
Idempotent operations are safer candidates for probe traffic because a repeated attempt causes no extra effect.
Documenting the fallback behaviour helps client developers handle refusals in a predictable way.
""")

EXTRA = S("""
Operators can inspect breaker state during incidents.
Fallback answers should be clearly marked for callers.
Each dependency deserves its own tuned settings.
Trip events belong in the central service logs.
Probe traffic should use safe, repeatable operations.
Short timeouts give the breaker an early signal.
Shared dashboards help on-call staff spot open circuits.
""")

ABSTRACT = S("""
Remote dependencies in microservice systems can turn a local fault into a wider outage.
This study looks at how a circuit breaker contains such faults on a synchronous call path.
It combines a description of the breaker states with a small program and a mean-value model.
The model estimates the fraction of incoming requests that complete successfully during a sustained fault.
""")


def research():
    return json.loads((FIXTURES / "preflight_replay_research.json").read_text(encoding="utf-8"))


def sized_names():
    from scripts import replay_content_sizes

    return list(replay_content_sizes.SIZES)


def sized(name):
    """Content authored for another report size; see scripts/replay_content_sizes.py."""
    from scripts import replay_content_sizes

    return replay_content_sizes.load(name)
