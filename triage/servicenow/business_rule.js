// Business rule on the request table (example name: u_scm_request).
// When: before insert. Uses the ScmTriage script include.
// Not run in a ServiceNow instance; tested with stand-in objects in triage/test.
(function executeBusinessRule(current, previous) {
    var text = (current.getValue('short_description') || '') + '. ' + (current.getValue('description') || '');
    var result = new ScmTriage().classify(text);

    current.setValue('u_route', result.route);
    current.setValue('u_confidence', result.confidence.toFixed(2));
    current.setValue('u_governance_review', result.flags.length > 0 ? 'true' : 'false');
    current.work_notes = 'Triage suggestion: ' + result.route +
        (result.signals.length ? ' (' + result.signals.join('; ') + ')' : ' (no rule matched)') +
        (result.flags.length ? '. Governance review: ' + result.flags.join(', ') : '') + '.';
})(current, previous);
