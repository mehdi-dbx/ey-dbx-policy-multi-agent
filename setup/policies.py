"""Fictional policies used by the blueprint. None of this is real policy text."""

_MARK = "Fictional policy for demonstration."


def _p(policy_id: str, persona: str, title: str, body: str) -> dict:
    return {
        "policy_id": policy_id,
        "title": title,
        "persona": persona,
        "country": "UAE",
        "version": "1.0",
        "body": f"{body.strip()} {_MARK}",
    }


POLICIES: list[dict] = [
    _p("POL-001", "Core", "Annual Leave",
       "Office-based employees accrue 30 calendar days of annual leave per year of service, earned "
       "monthly from the first day of employment. Leave must be requested in the HR portal at least "
       "14 days before the first day of absence and approved by the line manager. Up to 10 unused "
       "days may be carried into the next year and must be taken by 31 March; days beyond that are "
       "forfeited. Leave cannot be taken during the final month of a notice period without written "
       "approval. Public holidays that fall inside a leave period are not deducted from the "
       "balance. Leave may be split into at most four periods per year."),
    _p("POL-002", "Core", "Remote Working",
       "Office-based employees may work remotely for up to two days per week with the agreement of "
       "their line manager. Remote days are recorded in the HR portal before the start of the week. "
       "Employees must be reachable during core hours, 10:00 to 16:00, and must use the company "
       "laptop and the corporate VPN. Working from outside the country of employment requires prior "
       "approval from HR and is limited to 20 working days per year. Roles that handle physical "
       "documents or operate on-site equipment are not eligible. The arrangement can be withdrawn "
       "with one week of notice if operational needs change."),
    _p("POL-003", "Core", "Business Travel Expenses",
       "Business travel must be booked through the corporate travel desk. Economy class applies to "
       "flights under six hours; premium economy may be booked for longer flights. Hotel costs are "
       "reimbursed up to the city ceiling published by Finance. A daily meal allowance of 250 AED "
       "replaces itemised meal receipts. Expense claims must be submitted within 30 days of return, "
       "with receipts for every item above 100 AED. Personal extensions of a business trip are "
       "allowed at the employee's own cost when the manager agrees. Claims submitted after 60 days "
       "are not reimbursed."),
    _p("POL-004", "Core", "Code of Conduct",
       "All employees are expected to act with honesty, respect and care for safety. Gifts from "
       "suppliers above a value of 200 AED must be declined or declared to Compliance within five "
       "working days. Any personal interest in a supplier or competitor must be declared when it "
       "arises. Confidential information may only be shared with people who need it for their work. "
       "Harassment or discrimination of any kind is not tolerated. Concerns can be raised with a "
       "line manager, with HR, or through the confidential speak-up line, and nobody will be "
       "penalised for raising a concern in good faith."),
    _p("POL-005", "Pilot", "Annual Leave for Flight Crew",
       "Pilots are entitled to 42 calendar days of annual leave per year, granted in blocks through "
       "the annual leave bid. The bid opens on 1 September for the following year and is awarded by "
       "seniority within each fleet. At least one block of 14 consecutive days is guaranteed. Leave "
       "blocks start and end at home base and are protected from roster changes once published. "
       "Swaps between pilots of the same fleet and rank are allowed up to 45 days before the block "
       "starts, with scheduling approval. Up to 7 days may be carried into the next year. Leave "
       "cannot overlap with recurrent simulator training."),
    _p("POL-006", "Pilot", "Flight Duty and Rest Periods",
       "Flight duty periods are planned within the limits set by the regulator and the operations "
       "manual. After any duty, the minimum rest at home base is 12 hours or the length of the "
       "preceding duty, whichever is greater. After a duty crossing four or more time zones, an "
       "additional local night of rest is planned. Pilots must not accept a duty if they consider "
       "themselves unfit through fatigue and must file a fatigue report within 24 hours. No pilot is "
       "rostered for more than 100 flight hours in any 28 consecutive days. Standby at home counts "
       "at half its duration toward duty limits."),
    _p("POL-007", "Pilot", "Alcohol and Substance Rules",
       "Pilots must not consume alcohol within 12 hours before reporting for duty or standby, and "
       "must report with a breath alcohol concentration of zero. Use of any psychoactive substance "
       "is prohibited at all times. Prescribed medication must be cleared by an aeromedical examiner "
       "before the pilot operates. Random and with-cause testing may be carried out at any report "
       "time. A positive or refused test leads to immediate removal from duty and a formal "
       "investigation. A pilot who self-reports a dependency before a test is offered a confidential "
       "support programme."),
    _p("POL-008", "Pilot", "Simulator Training Allowance",
       "Pilots attending recurrent or conversion simulator training receive an allowance of 400 AED "
       "per simulator session to cover preparation time. Sessions scheduled between 22:00 and 06:00 "
       "attract a 50 percent supplement. When training takes place away from home base, hotel "
       "accommodation and ground transport are provided and the standard daily meal allowance "
       "applies. The allowance is paid with the salary of the month following the session. No "
       "allowance is paid for a session repeated because of an unsatisfactory result. Instructors "
       "are covered by a separate instructor pay scheme."),
    _p("POL-009", "Crew", "Cabin Crew Uniform and Grooming",
       "Cabin crew wear the complete company uniform whenever on duty and when travelling in "
       "uniform. The hat is worn during boarding, disembarkation and in terminal areas. Uniform "
       "items are replaced every 18 months, or earlier when worn, through the uniform store. Hair "
       "longer than collar length is tied back. Jewellery is limited to one watch, one ring per hand "
       "and one pair of small earrings. Visible tattoos must be covered while in uniform. Only the "
       "approved cabin shoes are worn in flight. Uniform items remain company property and are "
       "returned on leaving the company."),
    _p("POL-010", "Crew", "Layover Accommodation",
       "Cabin crew on a layover of more than six hours between duties are given a single hotel room "
       "in a property approved by Crew Welfare. Transport between the airport and the hotel is "
       "provided. A meal allowance for the layover is credited to the crew allowance card before "
       "departure. Crew may arrange their own accommodation only with the purser's knowledge and at "
       "their own cost, and must remain contactable. Room problems are reported to the purser, who "
       "contacts the duty welfare officer. Guests are not allowed to stay overnight in crew rooms."),
    _p("POL-011", "Crew", "Annual Leave for Cabin Crew",
       "Cabin crew are entitled to 30 calendar days of annual leave per year, plus 7 days in lieu of "
       "public holidays worked. Leave is requested in two bid rounds, in April and in October, and "
       "awarded on a rotating priority so that each crew member has first choice once every three "
       "years. A minimum block of 10 consecutive days is granted each year. Leave swaps are allowed "
       "between crew of the same grade up to 30 days before the block. Unused leave of up to 5 days "
       "carries into the next year. Leave is not granted during the first three months of service."),
    _p("POL-012", "Crew", "Alcohol and Substance Rules",
       "Cabin crew must not consume alcohol within 10 hours before reporting for duty or standby and "
       "must report with a breath alcohol concentration of zero. Alcohol must never be consumed in "
       "uniform, including after duty. Use of any psychoactive substance is prohibited. Medication "
       "that may cause drowsiness must be declared to the company clinic before a duty. Random "
       "testing can take place at report or on return to base. A positive or refused test leads to "
       "removal from duty and a formal investigation. Crew who ask for help with dependency before "
       "a test are referred to a confidential support programme."),
    _p("POL-013", "Technical", "Tooling and Licence Renewal",
       "Licensed engineers are responsible for keeping their licence and type ratings valid. The "
       "company pays the regulator's renewal fee and gives two paid study days before each renewal "
       "assessment. Renewal must be started at least 90 days before expiry. An engineer whose "
       "licence lapses may not certify work and is reassigned to supervised tasks until it is "
       "restored. Personal tools are checked against the toolbox inventory at the start and end of "
       "every shift. A missing tool is reported at once and the aircraft is not released until it is "
       "found or the area is cleared."),
    _p("POL-014", "Technical", "Shift Allowance",
       "Technical staff working rotating shifts receive a shift allowance of 15 percent of basic "
       "salary. Night shifts, between 22:00 and 06:00, attract an additional 60 AED per shift. Shift "
       "patterns are published at least 28 days ahead. A change made with less than 72 hours of "
       "notice is paid at one and a half times the hourly rate for the changed shift. Staff moved "
       "permanently to day work keep the allowance for three months. The allowance is not paid "
       "during unpaid leave. Overtime is governed by a separate policy."),
    _p("POL-015", "Technical", "Hangar Safety Equipment",
       "Everyone entering a hangar wears safety shoes, a high-visibility vest and hearing protection "
       "where signs require it. Eye protection is worn for grinding, drilling and work with fluids. "
       "A harness attached to an approved anchor is required for work above two metres. Safety "
       "equipment is issued free of charge and replaced when damaged. Damaged equipment is handed in "
       "and never reused. Visitors are escorted and issued with a vest and shoe covers. Work stops "
       "immediately when required equipment is not available, and the shift supervisor is told."),
    _p("POL-016", "Technical", "Annual Leave for Engineering Staff",
       "Engineering staff are entitled to 30 calendar days of annual leave per year. Shift workers "
       "request leave through the roster planner at least 45 days ahead so that licence cover on "
       "each shift is maintained; no more than two certifying engineers of the same rating may be on "
       "leave from one shift at the same time. Day workers follow the 14-day notice rule. Up to 10 "
       "days may be carried into the next year. Leave during planned heavy maintenance checks needs "
       "the approval of the maintenance manager."),
    _p("POL-017", "Executive", "Company Vehicle",
       "Executives at grade E2 and above may choose a company vehicle up to the lease value set for "
       "their grade, or a monthly car allowance instead. The company covers lease, insurance, "
       "servicing and fuel for business and private use within the country. The vehicle is replaced "
       "every four years. Only the executive and a spouse named on the insurance may drive it. "
       "Traffic fines are paid by the driver. The vehicle is returned on the last working day when "
       "employment ends. Switching between vehicle and allowance is possible once per lease term."),
    _p("POL-018", "Executive", "Executive Travel Class",
       "Executives travel in business class on flights longer than three hours and in economy on "
       "shorter flights. First class is not booked at company cost. Travel on the company's own "
       "services is preferred where a reasonable schedule exists. A spouse may accompany an "
       "executive at company cost on one business trip per year when the event formally invites "
       "partners. Upgrades obtained with personal miles are permitted. Hotel bookings follow the "
       "executive city ceilings published by Finance. All travel is booked through the corporate "
       "travel desk."),
    _p("POL-019", "Executive", "Long-Term Incentive Plan",
       "Executives may be invited each year to the long-term incentive plan. An award is expressed "
       "as a percentage of basic salary and vests after three years, subject to company performance "
       "against targets set at grant and to continued employment. Vesting ranges from nothing to 150 "
       "percent of the award. An executive who resigns before vesting forfeits unvested awards; "
       "retirement and redundancy are treated on a time-apportioned basis. Awards may be reduced or "
       "recovered in cases of misconduct or material misstatement. Participation in one year gives "
       "no right to participation in later years."),
    _p("POL-020", "Executive", "Annual Leave for Executives",
       "Executives are entitled to 35 calendar days of annual leave per year. Leave is agreed "
       "directly with the executive's own manager and recorded in the HR portal. An executive on "
       "leave names a deputy with delegated authority for the period. Up to 15 unused days may be "
       "carried into the next year. Executives are expected to take at least one unbroken period of "
       "two weeks each year. Leave is not normally taken during the annual budget cycle in "
       "November without the agreement of the chief executive's office."),
]
