// Sakuli v2 test case: sign in to Nordbank and check the accounts dashboard.
// Frozen fixture of the spec-033 skills benchmark. It records step timings
// with testCase.endOfStep and captures no values.
(async () => {
    const testCase = new TestCase("Nordbank login");
    try {
        await _navigateTo("file:///home/pwuser/tests/journey/login.html");
        await _setValue(_textbox("username"), "demo");
        await _setPassword(_password("password"), "Passw0rd!");
        await testCase.endOfStep("Open sign-in page", 10);

        await _click(_submit("Sign in"));
        await testCase.endOfStep("Sign in", 10);

        await _highlight(_byId("account-name"));
        await _assertEqual("Demo Checking Account", await _getText(_byId("account-name")));
        await testCase.endOfStep("Check dashboard", 10);
    } catch (e) {
        await testCase.handleException(e);
    } finally {
        await testCase.saveResult();
    }
})().then(done);
