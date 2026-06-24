// ===============================
// GLOBALS
// ===============================
const API_BASE = window.location.origin.includes("127.0.0.1:5000")
    || window.location.origin.includes("localhost:5000")
    ? window.location.origin
    : "http://127.0.0.1:5000";
const AUTH_TOKEN_KEY = "smartEnergyAuthToken";

let currentUser = null;
let currentPrediction = null;
let currentPredictionId = null;

let dailyChart;
let weeklyChart;
let comparisonChart;

// ===============================
// HELPERS
// ===============================

function updateValue(id, value) {
    document.getElementById(id + "Value").textContent = value;
}

function getToken() {
    return localStorage.getItem(AUTH_TOKEN_KEY);
}

function setToken(token) {
    localStorage.setItem(AUTH_TOKEN_KEY, token);
}

function clearToken() {
    localStorage.removeItem(AUTH_TOKEN_KEY);
}

async function apiFetch(path, options = {}, includeAuth = true) {
    const headers = {
        "Content-Type": "application/json",
        ...(options.headers || {})
    };

    if (includeAuth) {
        const token = getToken();
        if (token) {
            headers.Authorization = `Bearer ${token}`;
        }
    }

    const response = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.error || "Request failed");
    }
    return data;
}

function initCharts() {
    dailyChart = new Chart(document.getElementById("dailyChart"), {
        type: "line",
        data: {
            labels: [...Array(24).keys()],
            datasets: [
                {
                    label: "kWh",
                    data: Array.from({ length: 24 }, () => 0),
                    borderColor: "#3b82f6",
                    backgroundColor: "rgba(59,130,246,0.18)",
                    tension: 0.35,
                    fill: true
                }
            ]
        },
        options: { responsive: true, maintainAspectRatio: false }
    });

    weeklyChart = new Chart(document.getElementById("weeklyChart"), {
        type: "bar",
        data: {
            labels: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            datasets: [
                {
                    label: "kWh",
                    data: Array.from({ length: 7 }, () => 0),
                    backgroundColor: "#10b981"
                }
            ]
        },
        options: { responsive: true, maintainAspectRatio: false }
    });

    comparisonChart = new Chart(document.getElementById("comparisonChart"), {
        type: "line",
        data: {
            labels: [],
            datasets: [
                { label: "Actual", data: [], borderColor: "#3b82f6", tension: 0.3 },
                { label: "Predicted", data: [], borderColor: "#10b981", tension: 0.3 }
            ]
        },
        options: { responsive: true, maintainAspectRatio: false }
    });
}

function renderChartsFromPrediction(payload) {
    if (!dailyChart || !weeklyChart || !comparisonChart) {
        return;
    }

    dailyChart.data.datasets[0].data = payload.dailyPattern || [];
    dailyChart.update();

    weeklyChart.data.datasets[0].data = payload.weeklyPattern || [];
    weeklyChart.update();

    comparisonChart.data.labels = payload.comparison?.labels || [];
    comparisonChart.data.datasets[0].data = payload.comparison?.actual || [];
    comparisonChart.data.datasets[1].data = payload.comparison?.predicted || [];
    comparisonChart.update();
}

// ===============================
// AUTH
// ===============================

function openAuthModal() {
    const modal = document.getElementById("authModal");
    if (modal) {
        modal.classList.remove("hidden");
        switchAuthTab("login");
    }
}

function closeAuthModal() {
    const modal = document.getElementById("authModal");
    if (modal) {
        modal.classList.add("hidden");
    }
}

function switchAuthTab(tab) {
    const loginTab = document.getElementById("loginTab");
    const registerTab = document.getElementById("registerTab");
    const loginForm = document.getElementById("loginForm");
    const registerForm = document.getElementById("registerForm");

    if (!loginTab || !registerTab || !loginForm || !registerForm) {
        return;
    }

    if (tab === "register") {
        loginForm.classList.add("hidden");
        registerForm.classList.remove("hidden");
        loginTab.className = "flex-1 py-4 text-center font-semibold text-slate-500 hover:text-slate-700";
        registerTab.className = "flex-1 py-4 text-center font-semibold text-blue-600 border-b-2 border-blue-600 bg-blue-50/50";
        return;
    }

    registerForm.classList.add("hidden");
    loginForm.classList.remove("hidden");
    registerTab.className = "flex-1 py-4 text-center font-semibold text-slate-500 hover:text-slate-700";
    loginTab.className = "flex-1 py-4 text-center font-semibold text-blue-600 border-b-2 border-blue-600 bg-blue-50/50";
}

async function handleLogin(event) {
    event.preventDefault();

    const email = document.getElementById("loginEmail")?.value?.trim()?.toLowerCase();
    const password = document.getElementById("loginPassword")?.value || "";
    if (!email || !password) {
        alert("Please enter your email and password.");
        return;
    }

    try {
        const data = await apiFetch(
            "/auth/login",
            {
                method: "POST",
                body: JSON.stringify({ email, password })
            },
            false
        );
        setToken(data.token);
        currentUser = data.user;
        closeAuthModal();
        await checkAuth();
    } catch (error) {
        alert(error.message || "Login failed.");
    }
}

async function handleRegister(event) {
    event.preventDefault();

    const name = document.getElementById("registerName")?.value?.trim();
    const email = document.getElementById("registerEmail")?.value?.trim()?.toLowerCase();
    const role = document.getElementById("registerRole")?.value || "user";
    const password = document.getElementById("registerPassword")?.value || "";

    if (!name || !email || password.length < 6) {
        alert("Please enter valid registration details (password min 6 chars).");
        return;
    }

    try {
        const data = await apiFetch(
            "/auth/register",
            {
                method: "POST",
                body: JSON.stringify({ name, email, role, password })
            },
            false
        );
        setToken(data.token);
        currentUser = data.user;
        closeAuthModal();
        await checkAuth();
    } catch (error) {
        alert(error.message || "Registration failed.");
    }
}

async function logout() {
    try {
        await apiFetch("/auth/logout", { method: "POST" }, true);
    } catch (error) {
        console.error(error);
    }
    clearToken();
    currentUser = null;
    await checkAuth();
}

async function checkAuth() {
    const token = getToken();
    if (!token) {
        currentUser = null;
        renderAuthUI();
        renderAdminPanel();
        renderUserProfile();
        return;
    }

    try {
        const data = await apiFetch("/auth/me", { method: "GET" }, true);
        currentUser = data.user;
    } catch (error) {
        clearToken();
        currentUser = null;
    }

    renderAuthUI();
    await Promise.all([renderAdminPanel(), renderUserProfile()]);
}

function renderAuthUI() {
    const authButtons = document.getElementById("authButtons");
    const userProfile = document.getElementById("userProfile");
    const userName = document.getElementById("userName");
    const dashboardLoginPrompt = document.getElementById("dashboardLoginPrompt");
    const dashboardContent = document.getElementById("dashboardContent");

    if (!currentUser) {
        authButtons?.classList.remove("hidden");
        userProfile?.classList.add("hidden");
        dashboardLoginPrompt?.classList.remove("hidden");
        dashboardContent?.classList.add("hidden");
        return;
    }

    authButtons?.classList.add("hidden");
    userProfile?.classList.remove("hidden");
    if (userName) {
        userName.textContent = currentUser.name;
    }
    dashboardLoginPrompt?.classList.add("hidden");
    dashboardContent?.classList.remove("hidden");
}

async function renderUserProfile() {
    const section = document.getElementById("userProfileSection");
    const profileName = document.getElementById("profileName");
    const profileEmail = document.getElementById("profileEmail");
    const profileRole = document.getElementById("profileRole");
    const profileInitials = document.getElementById("profileInitials");
    const historyContainer = document.getElementById("userPredictionHistory");

    if (!currentUser) {
        section?.classList.add("hidden");
        return;
    }

    section?.classList.remove("hidden");
    if (profileName) profileName.textContent = currentUser.name;
    if (profileEmail) profileEmail.textContent = currentUser.email;
    if (profileRole) profileRole.textContent = (currentUser.role || "user").toUpperCase();
    if (profileInitials) {
        const initials = currentUser.name
            .split(" ")
            .map((s) => s[0])
            .join("")
            .slice(0, 2)
            .toUpperCase();
        profileInitials.textContent = initials || "U";
    }

    if (!historyContainer) {
        return;
    }

    try {
        const data = await apiFetch("/predictions/my", { method: "GET" }, true);
        const predictions = data.predictions || [];
        if (predictions.length === 0) {
            historyContainer.innerHTML = '<p class="text-slate-500 text-center py-8">No predictions made yet. Try the dashboard!</p>';
            return;
        }

        historyContainer.innerHTML = predictions
            .slice(0, 10)
            .map((item) => `
                <div class="flex items-center justify-between bg-slate-50 border border-slate-200 rounded-xl px-4 py-3">
                    <span class="text-slate-600 text-sm">${new Date(item.timestamp).toLocaleString()}</span>
                    <span class="font-semibold text-blue-700">${Number(item.prediction).toFixed(3)} kWh</span>
                </div>
            `)
            .join("");
    } catch (error) {
        historyContainer.innerHTML = '<p class="text-slate-500 text-center py-8">Unable to load history.</p>';
    }
}

async function renderAdminPanel() {
    const adminPanel = document.getElementById("adminPanel");
    const usersCount = document.getElementById("totalUsers");
    const predictionsCount = document.getElementById("totalPredictions");
    const userTableBody = document.getElementById("userTableBody");

    if (!currentUser || currentUser.role !== "admin") {
        adminPanel?.classList.add("hidden");
        return;
    }

    adminPanel?.classList.remove("hidden");

    try {
        const [stats, usersData] = await Promise.all([
            apiFetch("/admin/stats", { method: "GET" }, true),
            apiFetch("/admin/users", { method: "GET" }, true)
        ]);

        if (usersCount) usersCount.textContent = String(stats.totalUsers ?? 0);
        if (predictionsCount) predictionsCount.textContent = String(stats.totalPredictions ?? 0);

        if (userTableBody) {
            userTableBody.innerHTML = (usersData.users || [])
                .map((user) => `
                    <tr>
                        <td class="px-6 py-4">
                            <div class="font-medium text-slate-800">${user.name}</div>
                            <div class="text-sm text-slate-500">${user.email}</div>
                        </td>
                        <td class="px-6 py-4">
                            <span class="inline-flex px-2 py-1 rounded-full text-xs font-semibold ${user.role === "admin" ? "bg-purple-100 text-purple-700" : "bg-blue-100 text-blue-700"}">
                                ${(user.role || "user").toUpperCase()}
                            </span>
                        </td>
                        <td class="px-6 py-4 text-slate-600">${user.joinedAt || "-"}</td>
                        <td class="px-6 py-4 text-slate-600">${user.predictionCount || 0}</td>
                        <td class="px-6 py-4 text-slate-500 text-sm">-</td>
                    </tr>
                `)
                .join("");
        }
    } catch (error) {
        console.error("Admin panel load failed:", error);
    }
}

// ===============================
// PREDICTION
// ===============================

async function predictEnergy() {
    if (!currentUser) {
        alert("Please log in first.");
        openAuthModal();
        return;
    }

    const hour = parseInt(document.getElementById("hour").value, 10);
    const day = parseInt(document.getElementById("day").value, 10);
    const month = parseInt(document.getElementById("month").value, 10);
    const weekday = parseInt(document.getElementById("weekday").value, 10);

    try {
        const data = await apiFetch(
            "/predict",
            {
                method: "POST",
                body: JSON.stringify({ hour, day, month, weekday })
            },
            true
        );

        currentPrediction = Number(data.prediction).toFixed(3);
        currentPredictionId = data.predictionId;

        document.getElementById("predictionResult").textContent = currentPrediction;
        document.getElementById("resultContainer").classList.remove("hidden");

        renderChartsFromPrediction(data);
        await Promise.all([renderUserProfile(), renderAdminPanel()]);
    } catch (error) {
        alert(error.message || "Prediction failed.");
        console.error(error);
    }
}

async function savePrediction() {
    if (!currentUser) {
        alert("Please log in to save predictions.");
        openAuthModal();
        return;
    }

    if (!currentPredictionId) {
        alert("Please generate a prediction first.");
        return;
    }

    try {
        await apiFetch(
            "/predictions/bookmark",
            {
                method: "POST",
                body: JSON.stringify({ predictionId: currentPredictionId })
            },
            true
        );
        alert("Prediction saved successfully.");
        await Promise.all([renderUserProfile(), renderAdminPanel()]);
    } catch (error) {
        alert(error.message || "Could not save prediction.");
    }
}

// ===============================
// BOOTSTRAP
// ===============================

document.addEventListener("DOMContentLoaded", async function () {
    initCharts();
    await checkAuth();
});
