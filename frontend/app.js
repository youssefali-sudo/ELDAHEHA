const API = "";
const TOKEN_KEY = "eldaheha_access_token";
const $ = (id) => document.getElementById(id);
const token = () => sessionStorage.getItem(TOKEN_KEY);

$("year").textContent = new Date().getFullYear();

async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body) headers.set("Content-Type", "application/json");
  if (token()) headers.set("Authorization", `Bearer ${token()}`);
  const response = await fetch(API + path, { ...options, headers });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new Error(data?.detail || "حصل خطأ. حاول مرة تانية.");
  return data;
}

function showStatus(message, isError = false) {
  const status = $("auth-status");
  status.textContent = message;
  status.classList.toggle("error-text", isError);
}

function updateAccount(user) {
  const loggedIn = Boolean(user);
  $("logout").classList.toggle("hidden", !loggedIn);
  $("auth-form").classList.toggle("hidden", loggedIn);
  $("instructor-form").classList.toggle("hidden", !loggedIn || user.role !== "student");
  $("course-form").classList.toggle("hidden", !loggedIn || !["instructor", "admin"].includes(user.role));
  if (user) showStatus(`أهلاً بيك — نوع الحساب: ${user.role === "instructor" ? "مدرس" : user.role === "admin" ? "إدارة" : "طالب"}`);
}

function renderCourses(courses) {
  const list = $("course-list");
  list.replaceChildren();
  if (!courses.length) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "لسه مفيش كورسات منشورة. ارجع قريب أو انشر أول كورس كمدرس.";
    list.append(empty);
    return;
  }
  for (const course of courses) {
    const card = document.createElement("article");
    card.className = "course-card";
    const subject = document.createElement("span");
    subject.className = "course-subject";
    subject.textContent = course.subject || "كورس تعليمي";
    const title = document.createElement("h3");
    title.textContent = course.title;
    const description = document.createElement("p");
    description.textContent = course.description || "تفاصيل الكورس هتظهر هنا.";
    const meta = document.createElement("div");
    meta.className = "course-meta";
    const grade = document.createElement("span");
    grade.textContent = course.grade_level || "كل المراحل";
    const price = document.createElement("strong");
    price.textContent = Number(course.price).toLocaleString("ar-EG", { maximumFractionDigits: 2 }) + " ج.م";
    meta.append(grade, price);
    card.append(subject, title, description, meta);
    list.append(card);
  }
}

async function loadCourses() {
  const list = $("course-list");
  list.textContent = "جاري تحميل الكورسات...";
  try {
    const courses = await request("/api/v1/courses");
    renderCourses(courses);
  } catch (error) {
    list.textContent = "تعذر تحميل الكورسات حاليًا. تأكد من تشغيل السيرفر.";
  }
}

async function login(email, password) {
  const data = await request("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password })
  });
  sessionStorage.setItem(TOKEN_KEY, data.access_token);
  const user = await request("/api/v1/auth/me");
  updateAccount(user);
}

$("auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const email = $("email").value.trim();
  const password = $("password").value;
  try {
    await login(email, password);
  } catch (error) {
    showStatus(error.message, true);
  }
});

$("register").addEventListener("click", async () => {
  const email = $("email").value.trim();
  const password = $("password").value;
  if (!email || password.length < 10) {
    showStatus("اكتب بريدًا صحيحًا وكلمة مرور من 10 أحرف على الأقل.", true);
    return;
  }
  try {
    await request("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password })
    });
    await login(email, password);
    showStatus("تم إنشاء حسابك بنجاح.");
  } catch (error) {
    showStatus(error.message, true);
  }
});

$("logout").addEventListener("click", () => {
  sessionStorage.removeItem(TOKEN_KEY);
  updateAccount(null);
  showStatus("تم تسجيل الخروج من هذا الجهاز.");
});

$("instructor-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await request("/api/v1/instructors/apply", {
      method: "POST",
      body: JSON.stringify({
        display_name: $("instructor-name").value.trim(),
        bio: $("instructor-bio").value.trim() || null
      })
    });
    updateAccount({ role: "instructor" });
    showStatus("اتفعّلت مساحة المدرس. تقدر تنشر كورساتك مباشرة.");
  } catch (error) {
    showStatus(error.message, true);
  }
});

$("course-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await request("/api/v1/courses", {
      method: "POST",
      body: JSON.stringify({
        title: $("course-title").value.trim(),
        description: $("course-description").value.trim() || null,
        subject: $("course-subject").value.trim() || null,
        grade_level: $("course-grade").value.trim() || null,
        price: Number($("course-price").value)
      })
    });
    $("course-form").reset();
    showStatus("تم نشر الكورس وظهر في الكتالوج.");
    await loadCourses();
  } catch (error) {
    showStatus(error.message, true);
  }
});

$("refresh-courses").addEventListener("click", loadCourses);

async function restoreSession() {
  if (!token()) {
    updateAccount(null);
    return;
  }
  try {
    const user = await request("/api/v1/auth/me");
    updateAccount(user);
  } catch {
    sessionStorage.removeItem(TOKEN_KEY);
    updateAccount(null);
  }
}

loadCourses();
restoreSession();

if ("serviceWorker" in navigator && window.location.protocol === "https:") {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
