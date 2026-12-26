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
    ready, worn, slow, wait = [f"{float(v):.2f}" for v in policy_values()]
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
                "A Markov decision process describes a sequence of choices in terms of states, available actions, rewards and transition probabilities [1]. The state must retain the information needed to predict what happens after the next action. Here a condition check reveals either ready or worn before the operator acts."
            ),
            flow(
                "Events within a single maintenance decision.",
                "Observe condition",
                "Choose setting",
                "Earn points",
                "Update condition",
            ),
            p(
                "Assume the machine returns to the same decision point every shift. Running it may cause wear. Repair restores readiness at the end of the shift. Waiting earns a small reward and leaves the condition unchanged. These rules make each outcome depend on the current condition and choice alone."
            ),
            p(
                "A real service log might reveal that repeated repairs shorten the time to the next fault. If that history changes the risk for two otherwise identical machines, the present state description would be incomplete. An operator could add a repair count and estimate new transition probabilities for each group. Observation is another possible failure point. If a machine can appear ready while hiding damage, a controller may need to track a probability of wear using inspection history. The calculations here assume a reliable inspection."
            ),
        ],
        [
            p(
                "Use s0 for a ready machine and s1 for a worn one. The local action a0 means run in s0 and repair in s1. Action a1 means throttle in s0 and wait in s1. Each row gives a complete distribution over the next condition. The immediate reward is fixed before the random outcome."
            ),
            table(
                "Assumed transitions",
                """State and action|Next s0|Next s1|Points
s0, run|0.50|0.50|6
s0, throttle|1.00|0.00|4
s1, repair|1.00|0.00|2
s1, wait|0.00|1.00|1""",
                (0.4, 0.2, 0.2, 0.2),
            ),
            p(
                "Read the first row as a coin flip after production. The machine earns six points even when it becomes worn. In contrast, throttling yields four points with certain readiness. Both options use the same reward scale and occupy an entire shift."
            ),
            p(
                "Every pair of probabilities sums to one. A zero excludes that outcome by assumption. In particular, waiting never repairs damage spontaneously. There is no terminal state or separate repair charge. The two points assigned to repair already account for the effort required by that action."
            ),
            p(
                "A constant discount of 0.80 applies once between shifts. It keeps the total finite even if the machine operates indefinitely. As a boundary check, imagine a machine that earns the largest reward every shift. Its value cannot exceed thirty points, the sum of six times the geometric series with ratio four fifths. A calculated value above that ceiling would indicate a timing or scaling error. A second check is that a policy earning positive rewards cannot have negative value in this model. As a timing check, trace two successive shifts by hand. A run followed by repair earns six points immediately and two next shift. The present value of that particular reward pair is 7.60 points before any further continuation."
            ),
        ],
        [
            p(
                "Evaluate the policy that always takes a0. Its value at each state is the expected discounted sum of future points starting there. A second objective is to find whether either available deviation improves that return. Policy evaluation fixes the rule before comparing actions [2]."
            ),
            h("5. Scope"),
            p(
                "The comparison uses the same timing, reward scale and starting condition for each choice. After a single alternative action the agent returns to the prescribed policy. This isolates the immediate decision and its effect on the distribution of the next state."
            ),
            table(
                "Decision boundaries",
                """Assumption|Implication for the comparison
Full observation|The operator can distinguish both states before acting.
Stationary transitions|Probabilities remain constant across shifts.
Single machine|A repair never competes with another service job.
Additive rewards|The operator evaluates expected discounted points.
No shutdown|A next decision follows each completed action.""",
            ),
            p(
                "The objective excludes safety constraints and the cost of spare parts outside the stated reward model. A decision that maximizes these points could still violate a maintenance rule in practice. Such a rule should remove the unsafe choice from the available actions before the comparison begins. The choice of horizon also matters. If a factory closes after the current shift, the next condition has no continuation value. For a known closing date the operator would start at the final shift and work backward, recording how many decisions remain. For example, on the final shift a worn machine still earns more from repair than from waiting under the assumed payoffs. Different disposal costs could reverse that local choice."
            ),
        ],
        [
            p(
                "Write x for the value when ready and y for the value when worn. Following a0 from a ready machine earns six points. Split the discounted continuation equally between the two possible next states. Repair instead earns two points and leads to readiness with certainty."
            ),
            eq("x = 6 + 0.40x + 0.40y"),
            eq("y = 2 + 0.80x"),
            p(
                "Substitute the second equation into the first. The constant contribution is six plus four tenths of two. The coefficient of x combines the direct return to readiness with the path through repair. Moving both terms to the left gives the reduced equation below."
            ),
            eq("0.28x = 6.80"),
            p(
                f"Division gives an exact ready value of 170/7 points. Substitution gives 150/7 points when worn. The displayed pair is {ready} and {worn} points after rounding. Keep the fractions through the comparison so that a small advantage cannot arise from rounding alone."
            ),
            p(
                "For a separate check, the mean of the two fractions is 160/7. Discount that mean by four fifths and add six. The numerator becomes 128 plus 42 over the common denominator seven, recovering the ready value without solving the system again."
            ),
        ],
        [
            h("Results"),
            p(
                "For each state, compare a0 with choosing a1 for one shift. Throttling gives four points plus the discounted ready value. Waiting gives one point plus the discounted worn value. The table rounds each result to hundredths of a utility point."
            ),
            table(
                "Policy improvement",
                f"""Condition|Follow a0|Try a1 once|Preferred action
Ready|{ready}|{slow}|Run
Worn|{worn}|{wait}|Repair""",
                (0.26, 0.23, 0.23, 0.28),
            ),
            p(
                "The advantage of running is six sevenths of a point. Repair gains twenty-three sevenths over waiting. Both comparisons favor the original rule. Every available action has now been checked against the value of the policy, so the policy satisfies the optimality equation for this finite discounted model [3]."
            ),
            h("Benefits"),
            p(
                "The comparison identifies where a decision is sensitive to assumptions. The smaller margin in the ready state suggests checking the wear probability before refining the reward for waiting. The result also gives a useful audit trail. An analyst can recompute each alternative from the transition row and the same pair of exact continuation values."
            ),
            p(
                "Improving an action would require a fresh evaluation of the changed rule. Here no action changes, and the comparison ends. The exact action values clarify the comparison. Throttling gives 164/7 points and waiting gives 127/7 points. Subtracting each fraction from the corresponding policy value avoids comparing the immediate reward for one choice with the entire discounted return for another. Such a mismatch would make even an attractive alternative look poor. The margin also has an operational interpretation. A small increase in the reward for throttling could eliminate the advantage of running even if the transition model stayed exactly the same. In that event, compare the actions again."
            ),
        ],
        [
            p(
                "The hardest input to defend is the probability of wear. A maintenance log may contain many repairs but omit shifts without an incident. Using failures alone would suppress the denominator needed to estimate a transition rate. A useful record should capture every decision and its outcome."
            ),
            table(
                "Review before deployment",
                """Possible defect|Review action
Skipped observations|Reconcile shift logs with the operating calendar.
Ambiguous condition|Write inspection criteria before labeling a shift.
Missing action|Withhold an optimality claim until its outcomes are specified.
Changing equipment|Separate records before and after a major rebuild.
Unpriced hazards|Enforce mandatory stops outside the reward comparison.""",
            ),
            h("9. Conclusion"),
            p(
                "Running when ready and repairing when worn maximizes the assumed discounted return. That conclusion depends on the complete action set in this case. Knowing the values under a fixed policy alone cannot establish whether a different action would perform better."
            ),
            p(
                "A practical follow-up would record the starting condition, selected action and next condition together. Compare observed frequencies with the assumed rows and ask operators whether a single shift is a credible repair duration. Rebuild the decision model if a repair can span multiple shifts."
            ),
        ],
    ]
    pages[4].append(
        table(
            "Independent checks",
            """Check|Value in utility points
Ready reward|6
Ready continuation|128/7
Worn reward|2
Worn continuation|136/7
Policy values|170/7 when ready and 150/7 when worn""",
            (0.45, 0.55),
        )
    )
    pages[6].insert(
        1,
        p(
            "A further risk is that operators already select the gentlest setting when they suspect damage. A direct comparison of wear rates could then attribute the effect of hidden damage to throttling. Document the information used by the operator and compare like starting conditions before interpreting a difference as an effect of the action."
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
                "The interviewer offers to deposit the recording with the local archive. The narrator agrees to preservation and asks to review every public excerpt. A curator later requests a short clip for a public listening station. The deposit record answers where the file belongs. It leaves the curator’s proposed use open."
            ),
            p(
                "The Oral History Association describes participation as an ongoing relationship [1]. Applied here, that principle means returning to the narrator with the precise excerpt and exhibition context. A broad invitation to discuss the market would give the speaker little basis for weighing the risks of a public listening station. In a role play, give the narrator a copy of the proposed caption and ask the curator to explain where the clip would play. The narrator may accept the caption and decline the audio. The archive should be able to honor both choices independently."
            ),
        ],
        [
            p(
                "Participants should be able to describe the proposed audience, identify whose interests are involved and explain the evidence needed for each use. The first task is to compare a visitor reading a museum panel with a visitor downloading a recording for use elsewhere."
            ),
            table(
                "Questions for the review",
                """Decision|Evidence to request
Recording|Agreement to participate and the option to pause.
Preservation|Deposit terms and a named custodian for the master file.
Reading room|Conditions under which researchers may consult a copy.
Exhibit panel|The exact wording and attribution approved for display.
Online release|Explicit permission for copying and wider circulation.""",
            ),
            p(
                "A second task is to locate ambiguity. A phrase such as educational use might refer to a class meeting or to a public learning resource. The archive can present those possibilities separately and invite a choice in everyday language."
            ),
            p(
                "Success in the exercise means another curator can follow the decision from the request to the approval. Ask a peer to locate the approved passage and explain whether the voice may be played. If the peer needs the original interviewer to answer, the record needs more detail. For a final exercise, change just one condition. Imagine a visitor asks to record a video of the gallery panel. Ask the group to identify exactly where the proposed reuse leaves the original agreement. The curator can then draft a reply that explains what is permitted, who may consider a new request and why the student should wait before sharing a recording. A good reply names the specific passage and offers a way to ask for separate permission. It avoids guessing what the narrator would accept. Save the reply with the request so that future staff can understand the decision."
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
                "The case ends with a limited public use. The archive preserves the full testimony and visitors can encounter a memory of the market without hearing a private dispute. The decisive question is which version this speaker approved for this audience. Keep a copy of the approved proof with the decision and record the return of borrowed material when the show closes. The two classroom documents illustrate how the public text can travel separately from the internal note about restrictions. Neither document authorizes use of the original recording. A curator receiving only the panel copy should still check the archive record before arranging a loan."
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
