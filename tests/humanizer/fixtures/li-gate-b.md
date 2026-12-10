# Gate fixtures - synthetic LinkedIn drafts, half planted (g12-g20)

## g12 planted
Every quarter close feels the same.
The quarter close report pulls numbers from three systems.
Nobody trusts the report until finance reconciles the numbers.
Reconciliation takes a week, so the quarter close lags reality.
The lag hides risk until audit season.
Audit season turns the lag into findings.
Findings from audit season cost more than the report ever did.

## g13 clean
Cold outreach works when the first line proves you read their profile.
I answered three recruiter notes this month; each began with a reference to my actual work.
The other forty pitches led with generic flattery.
Effort scales: five minutes of reading beats five hundred words of pitch.
Reply rates showed it clearly.

## g14 planted
Documentation debt grows quietly.
Each undocumented decision adds to the documentation debt.
New hires inherit the documentation debt and repeat old mistakes.
We now review docs in the same meeting as code.
Code review without doc review missed half the context.
Missing context cost us a redesign last spring.
The redesign would have been one doc paragraph away.

## g15 clean
A good standup is short because the work is written down elsewhere.
We post blockers in a channel thread before the huddle.
The meeting itself covers only decisions that need a live argument.
Most days that takes four minutes.
The rest of the hour goes back to the team.

## g16 planted
Recruiting loops drift without calibration.
Calibration sessions keep the bar consistent across interviewers.
Without calibration, one interviewer's strong hire is another's reject.
We recalibrated last month and re-scored a batch of old loops.
Half the old loops moved a full band after recalibration.

## g17 planted
Our pricing page confused visitors.
Visitors abandoned the pricing page at the second scroll.
We cut the matrix from twelve cells to four.
The four remaining cells each carry one plain sentence.
Each sentence names the buyer, the limit, and the price.
Bounce rate dropped a third within the first week.

## g18 clean
Side projects teach prioritization faster than assigned work.
Nobody assigns you a deadline, so scope is your problem.
My last side project shipped with a tenth of the planned features.
Users noticed two of the cuts; the other eight never came up.
Cutting early was the whole lesson.

## g19 planted
Expense reports measure culture better than the values wall.
The values wall says collaboration, but the expense reports say otherwise.
Nobody reads the values wall twice.
Reimburse books instantly and reimburse conferences never.
Books yes, conferences never: the reports told the truth the wall would not.

## g20 planted
Downtime reviews found a single culprit.
The culprit was a queue consumer with unbounded retries.
Retries starved the consumer during peak traffic.
Peak traffic then backed up every downstream job.
We capped the retries and added a dead-letter lane.
The dead-letter lane caught the poison messages on day one.
Catching poison messages early kept the queue out of the next review.
