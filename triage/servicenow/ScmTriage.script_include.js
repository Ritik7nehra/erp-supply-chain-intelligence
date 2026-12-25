// Generated from triage/rules.json by triage/model.py. Do not edit by hand.
// Rules only (no text model). Written in ES5 for ServiceNow's server scripts.
var ScmTriage = Class.create();
ScmTriage.prototype = {
    initialize: function () {
        this.rules = {
            "classes": [
                "analytics",
                "automation",
                "ai"
            ],
            "signals": [
                {
                    "class": "analytics",
                    "weight": 2,
                    "name": "asks a question about what happened",
                    "pattern": "^(?:which|what|why|how|who|where|is there|do |does |did |are |have |has )"
                },
                {
                    "class": "analytics",
                    "weight": 2,
                    "name": "wants to see or compare figures",
                    "pattern": "\\b(?:show|chart|plot|graph|compare|break ?down|breakdown|overview|summary of|figures|numbers|facts|list|count|rank(?:ed)?|top (?:ten|five|\\d+))\\b"
                },
                {
                    "class": "analytics",
                    "weight": 2,
                    "name": "report or dashboard",
                    "pattern": "\\b(?:dashboard|report|view|visuali[sz]e|filter)\\b"
                },
                {
                    "class": "analytics",
                    "weight": 1,
                    "name": "understanding or explaining",
                    "pattern": "\\b(?:understand|analy[sz]e|investigate|whether|trend|share of|percentage|average|difference|concentrated)\\b"
                },
                {
                    "class": "analytics",
                    "weight": 1,
                    "name": "looks back at a period",
                    "pattern": "\\b(?:last (?:month|quarter|year|twelve|spring|week)|past (?:two |few )?years?|since (?:january|april)|this (?:year|spring)|history|historic)\\b"
                },
                {
                    "class": "automation",
                    "weight": 3,
                    "name": "runs on a schedule",
                    "pattern": "\\b(?:every (?:morning|monday|tuesday|wednesday|thursday|friday|day|night|hour|week|month)|each (?:night|morning|day|week|month)|nightly|daily at|at month end|month end|schedul(?:e|ed))\\b"
                },
                {
                    "class": "automation",
                    "weight": 3,
                    "name": "triggered by an event",
                    "pattern": "(?:^when\\b|\\bas soon as\\b|\\bonce (?:an?|the|their)\\b|\\bwhen (?:an?|the) \\w+|\\bwhenever\\b|\\bafter (?:each|three|two|four|\\d+) \\w+|\\bif (?:an?|the) \\w+)"
                },
                {
                    "class": "automation",
                    "weight": 2,
                    "name": "moves or sends things",
                    "pattern": "\\b(?:send|email|notify|alert|remind|copy|sync|push|transmit|rename|file (?:them|it)|post it|forward|print)\\b"
                },
                {
                    "class": "automation",
                    "weight": 2,
                    "name": "enforces a fixed rule",
                    "pattern": "\\b(?:block|stop (?:anyone|people|users)|lock|disable|route|assign|escalate|approve|sign off|mandatory|lookup table|under the|over \\w+ (?:thousand |dollars)|exactly)\\b"
                },
                {
                    "class": "automation",
                    "weight": 2,
                    "name": "removes manual work",
                    "pattern": "\\b(?:automatically|without (?:anyone|manual|us)|by hand|retype|double entry|manual(?:ly)?|clicking)\\b"
                },
                {
                    "class": "automation",
                    "weight": 1,
                    "name": "creates a record or task",
                    "pattern": "\\b(?:create|raise|open) (?:an? |the )?(?:ticket|requisition|draft|file|task|record|user|access)\\b"
                },
                {
                    "class": "ai",
                    "weight": 4,
                    "name": "predicts something not yet known",
                    "pattern": "\\b(?:predict|forecast(?:ing)? (?!was)|anticipate|likely to|at risk|will (?:sell|be|run|fail|arrive)|before (?:it|they) happen|estimate)\\b"
                },
                {
                    "class": "ai",
                    "weight": 4,
                    "name": "reads unstructured input",
                    "pattern": "\\b(?:scanned|photos?|images?|handwritten|free text|emails? by|complaints?|contracts?|pdfs?|voice|comments?|descriptions?|what they (?:wrote|are asking))\\b"
                },
                {
                    "class": "ai",
                    "weight": 4,
                    "name": "recommends under uncertainty",
                    "pattern": "\\b(?:recommend|suggest|optimi[sz]e|best (?:price|action)|propose|adjust as)\\b"
                },
                {
                    "class": "ai",
                    "weight": 4,
                    "name": "judges or finds patterns",
                    "pattern": "\\b(?:unusual|fraud|anomal\\w*|probably|similar|duplicates? even|classify|sort incoming|detect|spot|learn|guess|identify which)\\b"
                },
                {
                    "class": "ai",
                    "weight": 3,
                    "name": "language in, language out",
                    "pattern": "\\b(?:summari[sz]e|draft (?:a )?repl\\w*|translate|chat ?bot|chat assistant|plain (?:language|english)|answers? (?:vendors'|questions))"
                }
            ],
            "flags": [
                {
                    "name": "personal data",
                    "pattern": "\\b(?:employee|staff member|salary|payroll|personal|home address|phone numbers?|date of birth|new starters?|customer complaints?|customers who|sales rep)\\b"
                },
                {
                    "name": "affects a person",
                    "pattern": "\\b(?:hire|fire|performance of|credit (?:limit|check)|access|disciplin\\w*|bonus)\\b"
                },
                {
                    "name": "moves money or stock",
                    "pattern": "\\b(?:pay(?:ment)?s?|refund|post it|post the invoice|release (?:the )?(?:order|payment|stock)|write off|adjust stock|raise a (?:draft )?requisition|transmit it)\\b"
                },
                {
                    "name": "data leaves the company",
                    "pattern": "\\b(?:to the vendor|to the customer|each vendor|external|third party|outside|by text|cloud)\\b"
                }
            ]
        };
        this.prior = 0.5;
        this.threshold = 0.4;
    },

    classify: function (text) {
        var lowered = String(text || '').toLowerCase().replace(/^\s+|\s+$/g, '');
        var matches = function (item) { return new RegExp(item.pattern).test(lowered); };
        var signals = this.rules.signals.filter(matches);
        var classes = this.rules.classes;
        var prior = this.prior;
        var scores = classes.map(function (name) {
            return signals.reduce(function (total, s) { return s['class'] === name ? total + s.weight : total; }, 0);
        });
        var total = scores.reduce(function (a, b) { return a + b; }, 0) + prior * classes.length;
        var probabilities = scores.map(function (score) { return (score + prior) / total; });
        var best = probabilities.indexOf(Math.max.apply(null, probabilities));
        return {
            route: probabilities[best] >= this.threshold ? classes[best] : 'needs review',
            confidence: probabilities[best],
            signals: signals.map(function (s) { return s.name; }),
            flags: this.rules.flags.filter(matches).map(function (f) { return f.name; })
        };
    },

    type: 'ScmTriage'
};
