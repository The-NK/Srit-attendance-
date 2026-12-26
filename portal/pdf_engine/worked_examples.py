"""Reproducible, opt-in worked examples. Only constant demonstration SQL is executed."""

from fractions import Fraction

from .library_content import h, p, eq

TOPICS = {
    "mini": ("Relational Database Normalization for E-Commerce Order Management", 24),
    "caseStudy": ("Policy Evaluation for a Maintenance Agent", 9),
    "seminar": ("Consent and Access in Oral History Archives", 9),
}


def matches(kind, topic):
    return topic.strip().casefold() == TOPICS[kind][0].casefold()


def table(caption, text, widths=(0.30, 0.70)):
    return (
        "table",
        [row.split("|") for row in text.splitlines()],
        list(widths),
        caption,
    )


def flow(caption, *nodes):
    return ("fig", "flow", caption, list(nodes))


def policy_values():
    # Solve the two simultaneous equations exactly, then test both alternatives.
    discount = Fraction(4, 5)
    ready = (6 + discount * 2 / 2) / (1 - discount / 2 - discount**2 / 2)
    worn = 2 + discount * ready
    return ready, worn, 4 + discount * ready, 1 + discount * worn


def maintenance(title, sections):
    ready_f, worn_f, slow_f, wait_f = policy_values()
    ready, worn, slow, wait = [f"{float(v):.2f}" for v in (ready_f, worn_f, slow_f, wait_f)]
    adv_run = ready_f - slow_f
    throttle_cutoff = 4 + adv_run
    # Worst-case wear sensitivity (p = 1.00): x = 6 + 0.80 y, y = 2 + 0.80 x -> x = 190/9, y = 170/9
    wc_discount = Fraction(4, 5)
    wc_ready_f = (6 + wc_discount * 2) / (1 - wc_discount**2)
    wc_slow_f = 4 + wc_discount * wc_ready_f
    wc_ready, wc_slow = f"{float(wc_ready_f):.2f}", f"{float(wc_slow_f):.2f}"
    pages = [
        [
            p(
                "A maintenance agent must decide whether to run a machine or protect its condition. A high reward today can leave a worn machine for the next shift. The case asks whether a fixed rule can justify that risk when a gentler setting is available."
            ),
            p(
                "Consider an illustrative machine with a visible condition at the start of each shift. In the ready state the operator can produce at full speed or throttle back. In the worn state the choices are to repair or wait. The same choices recur indefinitely. The operator values a reward next shift at four fifths of its value now."
            ),
            p(
                "The study specifies the full transition model, evaluates the proposed rule and tests every alternative against the resulting values. The rewards are assumed utility points. No costs or operating data were collected from a plant."
            ),
            p(
                "The decision matters because an immediate comparison omits the effect of the chosen action on the next state. A separate substitution check shows whether the calculated values actually reproduce the expected rewards. The final recommendation applies only to this model. A supervisor could challenge the assumed rule by proposing a different machine setting. To compare it fairly, the supervisor would need to specify both the reward and the chance of each outcome under that setting. A missing alternative would leave the broader question of optimality open. This distinction guides the interpretation of the results. It also makes clear which assumptions a supervisor would have to revisit before changing the operating rule."
            ),
        ],
        [
            p(
                "A Markov decision process describes sequential choices through states, available actions, immediate rewards and transition probabilities [1]. The Markov property requires that the current state retain all information needed to predict the distribution of the next state. Here a condition check reveals either ready (s₀) or worn (s₁) before the operator acts."
            ),
            (
                "fig",
                "state",
                "Two-state maintenance MDP showing actions, transition probabilities and rewards.",
                {
                    "title": "Maintenance MDP state-transition model (γ = 0.80)",
                    "states": [
                        {"name": "s₀ (Ready)", "detail": "run: +6 | throttle: +4"},
                        {"name": "s₁ (Worn)", "detail": "repair: +2 | wait: +1"},
                    ],
                    "transitions": [
                        {"from": 0, "to": 0, "label": "run 0.50, throttle 1.00"},
                        {"from": 0, "to": 1, "label": "run (p = 0.50)"},
                        {"from": 1, "to": 0, "label": "repair (p = 1.00)"},
                        {"from": 1, "to": 1, "label": "wait (p = 1.00)"},
                    ],
                },
            ),
            p(
                "Figure 1 illustrates the closed two-state dynamics across shifts. Running from s₀ earns the highest immediate output but introduces a fifty percent chance of wear. Repairing from s₁ deterministically restores readiness at the end of the shift, whereas waiting yields one utility point and leaves the machine worn."
            ),
            p(
                "Under discounted infinite-horizon evaluation, a stationary policy π assigns a single action to every state and induces a fixed linear system of Bellman expectation equations [1, 2]. Because the discount factor γ = 0.80 lies strictly below one, the Bellman expectation operator is a contraction mapping with a unique finite fixed point regardless of how many shifts follow."
            ),
            p(
                "A real service log might reveal that repeated repairs shorten the time to the next fault. If that history changes the wear risk for two otherwise identical machines, a two-state model would be incomplete and the operator would augment the state with a repair counter. Similarly, if hidden damage makes a machine appear ready, a partially observable belief state would be needed; the calculations here assume reliable inspection."
            ),
        ],
        [
            p(
                "Use s₀ for a ready machine and s₁ for a worn one. The baseline policy a₀ chooses run in s₀ and repair in s₁, while the alternative action a₁ chooses throttle in s₀ and wait in s₁. Table 1 defines the complete transition probability distribution and immediate utility reward for each state-action pair."
            ),
            table(
                "Assumed transition probabilities and immediate rewards",
                """State and action|Next s₀|Next s₁|Points
s₀, run|0.50|0.50|6
s₀, throttle|1.00|0.00|4
s₁, repair|1.00|0.00|2
s₁, wait|0.00|1.00|1""",
                (0.4, 0.2, 0.2, 0.2),
            ),
            p(
                "Read the first row of Table 1 as a fair coin flip after production: the machine earns six points immediately even when it transitions to s₁. In contrast, throttling yields four points while guaranteeing readiness on the next shift. Both options occupy one full shift on a common utility scale."
            ),
            p(
                "Every transition row sums to one, and a zero entry excludes that outcome by assumption. In particular, waiting never repairs damage spontaneously, and there is no terminal absorbing state or separate maintenance surcharge because the two-point repair reward already reflects repair effort."
            ),
            p(
                "A constant discount factor γ = 0.80 applies once per shift, keeping the infinite-horizon return strictly finite. As an upper bound, earning the maximum reward of six points on every shift yields 6 / (1 − 0.80) = 30.00 points, so any computed state value above 30 points would expose a scaling error. Likewise, positive rewards forbid negative values. As a two-shift timing check, running then repairing gives 6 + 0.80 × 2 = 7.60 points before subsequent shifts."
            ),
            p(
                "The same geometric series provides an exact baseline for the safest deterministic strategy of throttling forever from s₀: earning 4 points on every shift produces 4 / (1 − 0.80) = 20.00 points. Meanwhile, waiting forever from s₁ yields 1 / (1 − 0.80) = 5.00 points. These two closed-form limits anchor the expected values before solving any simultaneous equations and verify that candidate policy values must lie strictly inside the interval from 5.00 to 30.00 points."
            ),
        ],
        [
            p(
                "The primary objective is to evaluate the fixed policy that always selects a₀ by solving for its expected discounted return from both states. The secondary objective is to perform one-step policy improvement to check whether deviating to a₁ in either state increases expected return [2]."
            ),
            h("5. Scope"),
            p(
                "Table 2 records the five modeling boundaries governing the comparison. Each single-step deviation executes a₁ for one shift and then resumes a₀, isolating the exact trade-off between immediate reward and discounted next-state value."
            ),
            table(
                "Modeling assumptions and decision boundaries",
                """Assumption|Implication for the comparison
Full observation|The operator distinguishes s₀ and s₁ accurately before acting.
Stationary transitions|Probabilities in Table 1 remain constant across shifts.
Single machine|A repair never competes for crew capacity with another unit.
Additive rewards|The operator maximizes expected discounted utility points.
Infinite horizon|A subsequent shift follows every completed action without shutdown.""",
            ),
            p(
                "The scope intentionally excludes safety interlocks, regulatory limits and spare-part lead times outside the assumed reward table. An action that maximizes abstract utility points could still breach plant safety rules, which must filter unsafe actions before optimization begins. The horizon also affects optimality: if the plant closes after the final shift, continuation value vanishes and finite-horizon backward induction replaces the stationary linear system."
            ),
            p(
                "Even on a single final shift with zero continuation value, running (6 points) still beats throttling (4 points) and repair (2 points) still beats waiting (1 point) under Table 1, whereas adding an end-of-life salvage penalty for repairing a retiring machine could reverse the worn-state preference. Restricting the evaluation to stationary policies over these four explicit actions keeps every proof self-contained and directly auditable."
            ),
        ],
        [
            p(
                "Write x for the policy value in s₀ and y for the policy value in s₁ under policy a₀. Running in s₀ yields six immediate points plus the discounted average of x and y, whereas repairing in s₁ yields two points plus the discounted value of returning to s₀."
            ),
            eq("x = 6 + 0.40x + 0.40y"),
            eq("y = 2 + 0.80x"),
            p(
                "Substitute the second Bellman expectation equation into the first. The constant term equals 6 + 0.40 × 2 = 6.80, and the combined coefficient of x becomes 1 − 0.40 − 0.40 × 0.80 = 0.28, giving the reduced linear equation below."
            ),
            eq("0.28x = 6.80"),
            p(
                f"Solving exactly yields x = 170/7 points when ready and y = 150/7 points when worn, rounding to {ready} and {worn} points. Retaining exact rational fractions through policy improvement prevents rounding errors from distorting close comparisons. Table 3 independently verifies both equations by substitution."
            ),
            p(
                "As a cross-check, the mean of 170/7 and 150/7 is 160/7; discounting by 4/5 gives 128/7, and adding 6 = 42/7 recovers 170/7 exactly without re-solving the linear system."
            ),
        ],
        [
            h("Results"),
            p(
                "For each state, Table 4 compares following a₀ against a one-step deviation to a₁ followed by a₀. Throttling in s₀ yields 4 + 0.80 × (170/7) = 164/7 points, while waiting in s₁ yields 1 + 0.80 × (150/7) = 127/7 points, rounded to hundredths."
            ),
            table(
                "One-step policy improvement comparison",
                f"""Condition|Follow a₀|Try a₁ once|Preferred action
Ready (s₀)|{ready}|{slow}|Run
Worn (s₁)|{worn}|{wait}|Repair""",
                (0.28, 0.22, 0.22, 0.28),
            ),
            p(
                "Running beats throttling by exactly 6/7 of a point, and repairing beats waiting by 23/7 points. Because no single-step deviation improves value in any state, policy a₀ satisfies the Bellman optimality equation for this discounted model [3]."
            ),
            h("Benefits"),
            p(
                "Exact rational evaluation exposes parameter sensitivity directly. Because the ready-state margin is only 6/7 ≈ 0.86 points, raising the throttling reward above 4 + 6/7 = 34/7 ≈ "
                + f"{float(throttle_cutoff):.2f} points would make throttling preferable even with unchanged wear probabilities. In contrast, the worn-state margin of 23/7 ≈ 3.29 points is nearly four times wider, showing that wear and throttle rewards in s₀ deserve priority over refining waiting rewards."
            ),
            p(
                f"A worst-case boundary check strengthens this conclusion. Even if full-speed running caused wear with certainty (p = 1.00), solving x = 6 + 0.80y with y = 2 + 0.80x gives x = 190/9 ≈ {wc_ready} points, whereas one-step throttling yields 4 + 0.80 × (190/9) = 188/9 ≈ {wc_slow} points—still 2/9 points lower. Therefore, overturning run-and-repair requires changing the reward spread or repair duration rather than wear frequency alone."
            ),
            p(
                "Keeping exact continuation fractions also creates an auditable trail: an engineer can recompute any candidate action directly from its transition row and the shared (170/7, 150/7) value pair without risking apples-to-oranges comparisons between immediate rewards and full discounted returns."
            ),
        ],
        [
            p(
                "The hardest input to defend in practice is the wear transition probability. Maintenance logs frequently record repairs while omitting trouble-free shifts, which inflates apparent failure rates by shrinking the observation denominator. Reliable estimation requires logging every shift decision and resulting state."
            ),
            table(
                "Operational risks and pre-deployment review actions",
                """Possible defect|Review action
Skipped observations|Reconcile shift logs against the full operating calendar.
Ambiguous condition|Define measurable inspection thresholds for s₀ and s₁.
Missing action|Withhold optimality claims until every option is modeled.
Changing equipment|Reset transition counts after major overhauls or rebuilds.
Unpriced hazards|Enforce mandatory safety stops outside utility rewards.""",
            ),
            h("9. Conclusion"),
            p(
                f"Under the declared transitions in Table 1 and discount factor γ = 0.80, running in s₀ (value {ready} points) and repairing in s₁ (value {worn} points) uniquely maximizes expected discounted return across the modeled action set. Both exact rational substitution (Table 3) and one-step Bellman improvement (Table 4) confirm optimality within these assumptions [2, 3]."
            ),
            p(
                "A practical next step is to collect paired shift records capturing starting condition, chosen setting, next condition and actual repair duration. Comparing empirical transition frequencies against Table 1—and extending the state space if repairs ever span multiple shifts—ensures the model remains valid before guiding live scheduling."
            ),
        ],
    ]
    pages[4].append(
        table(
            "Independent rational substitution checks",
            """Check|Value in utility points
Ready immediate reward|6
Ready discounted continuation|128/7
Worn immediate reward|2
Worn discounted continuation|136/7
Verified policy values|170/7 in s₀ and 150/7 in s₁""",
            (0.45, 0.55),
        )
    )
    pages[6].insert(
        1,
        p(
            "Selection bias creates a second pitfall: experienced operators often throttle preemptively when they sense vibration or heat, which can make throttling appear correlated with failures caused by pre-existing wear. Recording sensor diagnostics alongside chosen actions prevents confounding hidden damage with action effects."
        ),
    )
    return dict(
        title=title,
        body=[
            (f"{i+1}. {sections[i]}", "", blocks)
            for i, blocks in zip([0, 1, 2, 3, 5, 6, 7], pages)
        ],
        refs=[
            f"UC Berkeley CS 188. {name}. https://inst.eecs.berkeley.edu/~cs188/textbook/mdp/{slug}.html"
            for name, slug in [
                ("Markov Decision Processes", "markov-decision-processes"),
                ("Policy Iteration", "policies-iteration"),
                ("Value Iteration", "value-iteration"),
            ]
        ],
    )


def oral_history(title, sections):
    pages = [
        [
            p(
                "A narrator agrees to record a memory of a neighborhood market. Later a student wants to play an excerpt at an exhibition. Does the archive have permission to share it? This seminar follows a fictional request from the interview invitation to the curator’s final decision."
            ),
            p(
                "The discussion draws on the Oral History Association’s guidance on participation, review and access. The example separates permission to record from permission to publish. It also considers how the voice of a narrator can identify someone even after a name disappears from the transcript."
            ),
            p(
                "The proposed exhibit uses a reviewed text extract. The audio remains restricted. A record of that choice lets a future curator answer a different request without guessing what the narrator meant. No interview or exhibition took place."
            ),
            p(
                "The practical exercise asks participants to read the permission record as an archivist would. They identify the requested audience, the precise material at issue and the person who can resolve any uncertainty before release. Participants also consider how a future request might change the audience and what additional review that change would require. The session closes with a draft response to the student and a short note for the next curator."
            ),
        ],
        [
            p(
                "Imagine a market vendor describing the day a familiar street closed to traffic. The recording captures voices in the background and a dispute with a neighbor. The speaker values the account as a record of local change but worries that the dispute might follow the family."
            ),
            flow(
                "How a proposed exhibit excerpt reaches a decision.",
                "Discuss intended use",
                "Record limits",
                "Review excerpt",
                "Authorize display",
            ),
            p(
                "Figure 1 summarizes the four-step review chain. The interviewer offers to deposit the recording with the local archive, and the narrator agrees to preservation while requesting review of every public excerpt. When a curator later requests an audio clip for a listening station, the deposit agreement establishes custody but leaves public playback unauthorized."
            ),
            p(
                "The Oral History Association describes participation as an ongoing relationship rather than a one-time signature [1]. Applied here, that principle requires returning to the narrator with the exact excerpt, venue and audience context. A broad initial invitation gives the speaker no reliable basis for weighing the risks of a public listening station."
            ),
            p(
                "During the seminar role play, participants provide the narrator with the proposed gallery caption and explain precisely where an audio kiosk would play. Because text display and voice playback carry different privacy risks, the narrator may approve the edited caption while declining the audio, and the archival workflow must record and enforce both choices independently. Treating consent as a continuing dialogue also builds trust across the wider neighborhood, making future narrators more willing to share nuanced accounts without fearing surprise publication."
            ),
        ],
        [
            p(
                "Participants should be able to describe the proposed audience, identify whose interests are involved and explain the evidence needed for each use summarized in Table 1. The first task is to compare a visitor reading a museum panel with a visitor downloading a recording for use elsewhere."
            ),
            table(
                "Consent evidence required by archival access stage",
                """Decision|Evidence to request
Recording|Agreement to participate and the option to pause.
Preservation|Deposit terms and a named custodian for the master file.
Reading room|Conditions under which researchers may consult a copy.
Exhibit panel|The exact wording and attribution approved for display.
Online release|Explicit permission for copying and wider circulation.""",
            ),
            p(
                "A second task is to locate ambiguity in deposit forms. A phrase such as educational use might refer to a closed classroom exercise or to an open public learning portal. Clear intake records separate these scopes explicitly and invite choices in everyday language."
            ),
            p(
                "A third objective is to distinguish legal title from ethical stewardship. Even when a standard deed of gift transfers physical custody or copyright to an archive, the Oral History Association ethics framework still expects curators to honor documented access restrictions, protect third parties named in passing, and seek narrator confirmation whenever a new display format alters exposure [1, 2]."
            ),
            p(
                "Success in the exercise means another curator can audit the decision from request to approval without consulting the original interviewer. Ask a peer to locate the approved passage and verify whether the voice may be played. For a closing drill, change one condition—such as a visitor asking to film the gallery panel—and identify where that reuse departs from the signed agreement. Draft a reply naming the exact passage, explaining what is permitted, and storing the decision with the file so future staff never guess the narrator’s intent."
            ),
        ],
        [
            p(
                "Before recording, describe the project and the archive in language the speaker can repeat back. Ask what should stay private and explain how the speaker can pause the conversation. The ethics guidance emphasizes informed participation and attention to possible harm [2]."
            ),
            h("A request to remove a name"),
            p(
                "During review the narrator circles a sentence about the neighbor. Removing the name seems simple until the curator notices that a stall location and a rare occupation identify the same person. A relative might also recognize the voice from a brief clip."
            ),
            table(
                "Review of the proposed display",
                """Material|Action in the illustrative review
Stall location|Generalize the location with the speaker’s agreement.
Neighbor’s name|Omit the passage containing the dispute.
Voice recording|Keep the audio in restricted custody.
Market description|Return the proposed quotation for approval.""",
            ),
            p(
                "This combination of seemingly benign clues illustrates mosaic identification: details that appear harmless in isolation can uniquely identify an unnamed bystander when read by local residents. Table 2 therefore pairs textual omission with location generalization and audio restriction so privacy holds against community knowledge, not just outside visitors."
            ),
            p(
                "Prepare a clean display copy and preserve the restricted original under the deposit terms. Explain each omission to the narrator. If an edit changes the meaning of a sentence, invite a different excerpt or leave the passage out. A short display can still acknowledge that the memory represents one person’s perspective. The narrator might approve a short description of the market opening at dawn while asking that a quarrel remain private. Read the new passage aloud, including the sentence on each side. Check that the edit leaves the original speaker’s account intact and does not shift responsibility for a remark to another vendor. Agree on the exact spelling of the public name and check it again on the final proof. Keep private contact details off the copy sent to the printer. These steps prevent a careful edit from being undone during production."
            ),
        ],
        [
            p(
                "A clear decision record helps the speaker shape the public account. It gives the curator a precise answer when another student asks for the audio. It also gives the archive a way to distinguish a later correction from a change in permission."
            ),
            (
                "fig",
                "compare",
                "Two records serve different readers.",
                {
                    "leftTitle": "Restricted deposit",
                    "leftPoints": [
                        "Original interview",
                        "Private review notes",
                        "Access agreement",
                        "Custodian contact",
                    ],
                    "rightTitle": "Public exhibit",
                    "rightPoints": [
                        "Approved extract",
                        "Agreed attribution",
                        "Context for visitors",
                        "Correction channel",
                    ],
                },
            ),
            p(
                "Figure 2 separates the restricted preservation dossier from the cleared public display package. Assigning distinct file identifiers and access-status tags prevents an unedited master recording or private review memo from being copied accidentally into a public exhibition folder."
            ),
            p(
                "For example, a visitor might question the date of the street closure. A curator can consult a municipal notice and add a contextual note. Keeping the original recording allows future researchers with permission to study how the narrator remembered the event."
            ),
            p(
                "The separation also protects the meaning of the excerpt. A student preparing a caption can read the approved wording alongside the context required by the narrator. When the exhibition closes, staff can remove the display copy without losing the preservation record or the reasons behind its restrictions. For the audience, a brief editorial note can explain why a transcript appears without a recording. Acknowledging the narrator’s choice gives visitors a way to understand the limits of the exhibit. It can also invite other residents to contribute memories on terms they understand. Invite comments through the archive so the narrator can choose whether to reply. Keep visitor contact information separate from the public display."
            ),
        ],
        [
            p(
                "Review takes time. A narrator may move away, lose access to email or prefer to discuss edits in person. An exhibition deadline can put pressure on a volunteer to treat silence as consent. The archive should agree on a fallback before announcing the program."
            ),
            table(
                "Limits of an access agreement",
                """Difficulty|Practical response
No reply|Hold the passage and use another cleared item.
Language barrier|Offer a translated summary and discuss the exact words.
Indirect identification|Review place names, occupations and family details together.
Copied material|Explain the limits of recall once a copy has circulated.
Changing custodians|Transfer the permission record with the restricted item.""",
            ),
            p(
                "Table 3 maps each operational difficulty to an actionable institutional safeguard. Notice that every safeguard errs on the side of caution when communication breaks down: an unanswered letter pauses release rather than implying approval, and translated summaries ensure narrators understand exactly what visitors will read [1, 2]."
            ),
            p(
                "There are limits even after careful review. A visitor can photograph a panel. A family member may interpret the story differently. An archive can correct its own copy and ask partners to update theirs, but it cannot promise complete withdrawal from public memory."
            ),
            p(
                "Local law and the terms of a particular deposit may impose further duties. Staff should refer unresolved rights questions to the responsible institution. The classroom exercise demonstrates a review process and cannot settle a legal dispute. A responsible project should plan for closure as well as opening day. Name the person who will remove the panel, account for spare prints and notify partner venues about the end of the loan. If a visitor has already shared a copy, explain the problem to the narrator and discuss appropriate next steps before contacting the visitor. A review date helps staff revisit restrictions that no longer serve their original purpose. An elapsed review date does not itself release the material. Record who made the new decision and the terms that authorize it. Leave the original restrictions in force while a new agreement is pending."
            ),
        ],
        [
            p(
                "At the exhibit desk, match the requested item to the signed review copy. In this example the narrator approves the market description under a chosen name for the gallery panel alone. The curator declines the listening station and records the reason."
            ),
            flow(
                "Release only the approved version of the market account.",
                "Match request",
                "Check wording",
                "Print panel",
                "Log removal",
            ),
            p(
                "If a teacher later asks to post the panel online, reopen the decision. Show the narrator the proposed page, explain who could copy it and offer the option to decline. Keep the new outcome alongside the earlier approval so the archive can account for both decisions."
            ),
            p(
                "The case ends with a limited public use. The archive preserves the full testimony and visitors can encounter a memory of the market without hearing a private dispute. The decisive question is which version this speaker approved for this audience. Keep a copy of the approved proof with the decision and record the return of borrowed material when the show closes. The two classroom documents illustrate how the public text can travel separately from the internal note about restrictions. Neither document authorizes use of the original recording. A curator receiving only the panel copy should still check the archive record before arranging a loan. Record the removal date and ask the borrower to confirm that all display copies have been withdrawn."
            ),
        ],
    ]
    return dict(
        title=title,
        body=[(name, "", blocks) for name, blocks in zip(sections, pages)],
        refs=[
            "Oral History Association. Principles and Best Practices. https://oralhistory.org/principles-and-best-practices-revised-2018/",
            "Oral History Association. Statement on Ethics. https://oralhistory.org/oha-statement-on-ethics/",
        ],
    )
