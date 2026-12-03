/* =========================================
   NUTRISCOPE SUPABASE AUTHENTICATION + MFA
========================================= */

(() => {
    const config = window.DASHBOARD_CONFIG || {};

    if (
        !window.supabase ||
        !config.SUPABASE_URL ||
        !config.SUPABASE_PUBLISHABLE_KEY
    ) {
        console.error("Supabase configuration or library is missing.");
        return;
    }

    const client = window.supabase.createClient(
        config.SUPABASE_URL,
        config.SUPABASE_PUBLISHABLE_KEY
    );

    window.supabaseClient = client;

    let registrationMode = false;
    let authenticated = false;
    let pendingFactorId = null;
    let sessionQueue = Promise.resolve();

    function element(id) {
        return document.getElementById(id);
    }

    function showMessage(message, isError = false) {
        const target = element("authMessage");
        target.textContent = message;
        target.style.color = isError ? "#b42318" : "";
    }

    function setAuthenticated(session) {
        authenticated = true;

        document.body.classList.add("authenticated");

        element("authView").hidden = true;
        element("signedInUser").hidden = false;
        element("logoutButton").hidden = false;
        element("mfaPanel").hidden = false;

        element("mfaLoginChallenge").hidden = true;

        const user = session.user;

        const displayName =
            user.user_metadata?.full_name ||
            user.user_metadata?.name ||
            user.email;

        element("signedInUser").textContent =
            displayName || "Signed in";

        window.dispatchEvent(
            new CustomEvent("nutriscope:authenticated", {
                detail: { session }
            })
        );

        refreshMfaStatus();
    }

    function setSignedOut() {
        authenticated = false;
        pendingFactorId = null;

        document.body.classList.remove("authenticated");

        element("authView").hidden = false;
        element("signedInUser").hidden = true;
        element("logoutButton").hidden = true;
        element("mfaPanel").hidden = true;

        element("authForm").hidden = false;
        element("toggleAuthMode").hidden = false;
        element("authDivider").hidden = false;
        element("googleLogin").hidden = false;
        element("githubLogin").hidden = false;

        element("mfaLoginChallenge").hidden = true;

        window.dispatchEvent(
            new CustomEvent("nutriscope:signedout")
        );
    }

    function showLoginChallenge(factorId) {
        pendingFactorId = factorId;

        element("authForm").hidden = true;
        element("toggleAuthMode").hidden = true;
        element("authDivider").hidden = true;
        element("googleLogin").hidden = true;
        element("githubLogin").hidden = true;

        element("mfaLoginChallenge").hidden = false;

        showMessage(
            "Two-factor authentication is required to continue."
        );
    }

    async function handleSession(session) {
        if (!session) {
            setSignedOut();
            return;
        }

        const { data, error } =
            await client.auth.mfa.getAuthenticatorAssuranceLevel();

        if (error) throw error;

        if (
            data.nextLevel === "aal2" &&
            data.currentLevel !== "aal2"
        ) {
            const { data: factors, error: factorError } =
                await client.auth.mfa.listFactors();

            if (factorError) throw factorError;

            const verifiedFactors = (factors.totp || [])
                .filter(factor => factor.status === "verified");

            if (!verifiedFactors.length) {
                throw new Error(
                    "Two-factor authentication is required, but no verified authenticator was found."
                );
            }

            showLoginChallenge(verifiedFactors[0].id);
            return;
        }

        element("mfaLoginChallenge").hidden = true;
        pendingFactorId = null;

        if (!authenticated) {
            setAuthenticated(session);
        }
    }

    function queueSessionHandling(session) {
        sessionQueue = sessionQueue
            .then(() => handleSession(session))
            .catch(error => {
                console.error("Session authentication failed:", error);
                showMessage(
                    error.message || "Unable to verify your session.",
                    true
                );
            });

        return sessionQueue;
    }

    async function refreshMfaStatus() {
        if (!authenticated) return;

        const status = element("mfaStatus");
        const enrollButton = element("mfaEnrollButton");
        const disableButton = element("mfaDisableButton");

        status.textContent = "Checking account security...";

        const { data, error } = await client.auth.mfa.listFactors();

        if (error) {
            status.textContent =
                "Unable to retrieve authentication settings.";
            enrollButton.hidden = false;
            disableButton.hidden = true;
            console.error(error);
            return;
        }

        const verified = (data.totp || [])
            .filter(factor => factor.status === "verified");

        if (verified.length > 0) {
            status.textContent =
                "Two-factor authentication is enabled for this account.";

            enrollButton.hidden = true;
            disableButton.hidden = false;
        } else {
            status.textContent =
                "Two-factor authentication is currently disabled.";

            enrollButton.hidden = false;
            disableButton.hidden = true;
        }
    }

    async function enrollMfa() {
        const status = element("mfaStatus");

        try {
            element("mfaEnrollButton").disabled = true;
            status.textContent = "Preparing authenticator setup...";

            // Remove abandoned, unverified enrollment attempts.
            const { data: existing, error: listError } =
                await client.auth.mfa.listFactors();

            if (listError) throw listError;

            for (const factor of (existing.totp || [])) {
                if (factor.status !== "verified") {
                    const { error } =
                        await client.auth.mfa.unenroll({
                            factorId: factor.id
                        });

                    if (error) throw error;
                }
            }

            const { data, error } = await client.auth.mfa.enroll({
                factorType: "totp",
                friendlyName: "NutriScope Authenticator"
            });

            if (error) throw error;

            pendingFactorId = data.id;

            element("mfaQrCode").src = data.totp.qr_code;
            element("mfaSecret").textContent = data.totp.secret;

            element("mfaSetup").hidden = false;
            status.textContent =
                "Scan the QR code and enter your authenticator code.";

        } catch (error) {
            status.textContent =
                error.message || "Unable to start authenticator setup.";
        } finally {
            element("mfaEnrollButton").disabled = false;
        }
    }

    async function verifyMfaEnrollment() {
        const code = element("mfaCode").value.trim();

        if (!/^\d{6}$/.test(code)) {
            element("mfaStatus").textContent =
                "Enter a valid six-digit authenticator code.";
            return;
        }

        if (!pendingFactorId) {
            element("mfaStatus").textContent =
                "Please start authenticator setup again.";
            return;
        }

        try {
            element("mfaVerifyButton").disabled = true;

            const { error } =
                await client.auth.mfa.challengeAndVerify({
                    factorId: pendingFactorId,
                    code
                });

            if (error) throw error;

            element("mfaCode").value = "";
            element("mfaSetup").hidden = true;

            element("mfaStatus").textContent =
                "Two-factor authentication successfully enabled.";

            pendingFactorId = null;

            await refreshMfaStatus();

        } catch (error) {
            element("mfaStatus").textContent =
                error.message || "Authenticator verification failed.";
        } finally {
            element("mfaVerifyButton").disabled = false;
        }
    }

    async function disableMfa() {
        if (!window.confirm(
            "Are you sure you want to disable two-factor authentication?"
        )) {
            return;
        }

        try {
            element("mfaDisableButton").disabled = true;

            const { data, error } =
                await client.auth.mfa.listFactors();

            if (error) throw error;

            for (const factor of (data.totp || [])) {
                if (factor.status === "verified") {
                    const { error: removeError } =
                        await client.auth.mfa.unenroll({
                            factorId: factor.id
                        });

                    if (removeError) throw removeError;
                }
            }

            element("mfaStatus").textContent =
                "Two-factor authentication has been disabled.";

            await refreshMfaStatus();

        } catch (error) {
            element("mfaStatus").textContent =
                error.message || "Unable to disable two-factor authentication.";
        } finally {
            element("mfaDisableButton").disabled = false;
        }
    }

    async function verifyLoginMfa() {
        const code = element("mfaLoginCode").value.trim();

        if (!/^\d{6}$/.test(code)) {
            showMessage("Enter a valid six-digit code.", true);
            return;
        }

        if (!pendingFactorId) {
            showMessage("No pending authenticator verification.", true);
            return;
        }

        try {
            element("mfaLoginVerify").disabled = true;
            showMessage("Verifying authenticator code...");

            const { error } =
                await client.auth.mfa.challengeAndVerify({
                    factorId: pendingFactorId,
                    code
                });

            if (error) throw error;

            element("mfaLoginCode").value = "";

            const { data, error: sessionError } =
                await client.auth.getSession();

            if (sessionError) throw sessionError;

            await queueSessionHandling(data.session);

        } catch (error) {
            showMessage(
                error.message || "Two-factor verification failed.",
                true
            );
        } finally {
            element("mfaLoginVerify").disabled = false;
        }
    }

    document.addEventListener("DOMContentLoaded", async () => {
        const form = element("authForm");
        const toggle = element("toggleAuthMode");
        const fullNameGroup = element("fullNameGroup");
        const heading = element("authHeading");
        const description = element("authDescription");
        const submit = element("authSubmit");

        toggle.addEventListener("click", () => {
            registrationMode = !registrationMode;

            fullNameGroup.hidden = !registrationMode;
            element("authFullName").required = registrationMode;

            heading.textContent = registrationMode
                ? "Create Your Account"
                : "Welcome Back";

            description.textContent = registrationMode
                ? "Register to access NutriScope."
                : "Sign in to access your nutritional insights dashboard.";

            submit.textContent = registrationMode
                ? "Create Account"
                : "Sign In";

            toggle.textContent = registrationMode
                ? "Already have an account? Sign in"
                : "Don't have an account? Register";

            showMessage("");
        });

        form.addEventListener("submit", async event => {
            event.preventDefault();

            submit.disabled = true;
            showMessage("Please wait...");

            const email = element("authEmail").value.trim();
            const password = element("authPassword").value;

            try {
                let result;

                if (registrationMode) {
                    const fullName =
                        element("authFullName").value.trim();

                    result = await client.auth.signUp({
                        email,
                        password,
                        options: {
                            data: { full_name: fullName },
                            emailRedirectTo: window.location.origin
                        }
                    });

                    if (!result.error && !result.data.session) {
                        showMessage(
                            "Registration successful. Check your email to confirm your account."
                        );
                        return;
                    }
                } else {
                    result = await client.auth.signInWithPassword({
                        email,
                        password
                    });
                }

                if (result.error) throw result.error;

                if (result.data.session) {
                    await queueSessionHandling(result.data.session);
                }

            } catch (error) {
                showMessage(
                    error.message || "Authentication failed.",
                    true
                );
            } finally {
                submit.disabled = false;
            }
        });

        async function signInWithProvider(provider) {
            showMessage("Redirecting to " + provider + "...");

            const { error } = await client.auth.signInWithOAuth({
                provider,
                options: {
                    redirectTo: window.location.origin
                }
            });

            if (error) showMessage(error.message, true);
        }

        element("googleLogin").addEventListener(
            "click",
            () => signInWithProvider("google")
        );

        element("githubLogin").addEventListener(
            "click",
            () => signInWithProvider("github")
        );

        element("logoutButton").addEventListener(
            "click",
            async () => {
                const { error } = await client.auth.signOut();

                if (error) {
                    console.error("Sign out failed:", error);
                }
            }
        );

        element("mfaEnrollButton").addEventListener(
            "click",
            enrollMfa
        );

        element("mfaVerifyButton").addEventListener(
            "click",
            verifyMfaEnrollment
        );

        element("mfaCancelButton").addEventListener(
            "click",
            async () => {
                if (pendingFactorId) {
                    await client.auth.mfa.unenroll({
                        factorId: pendingFactorId
                    });
                }

                pendingFactorId = null;
                element("mfaSetup").hidden = true;
                element("mfaCode").value = "";

                await refreshMfaStatus();
            }
        );

        element("mfaDisableButton").addEventListener(
            "click",
            disableMfa
        );

        element("mfaLoginVerify").addEventListener(
            "click",
            verifyLoginMfa
        );

        client.auth.onAuthStateChange((event, session) => {
            if (session) {
                queueSessionHandling(session);
            } else if (event === "SIGNED_OUT") {
                setSignedOut();
            }
        });

        const { data, error } = await client.auth.getSession();

        if (error) {
            showMessage(error.message, true);
            setSignedOut();
            return;
        }

        if (data.session) {
            await queueSessionHandling(data.session);
        } else {
            setSignedOut();
        }
    });
})();
