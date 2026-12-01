const API_BASE_KEY = "eldaheha_api_base";
const apiBase = () => {
  const saved = localStorage.getItem(API_BASE_KEY);
  if (saved) return saved.replace(/\/+$/, "");
  if (["http:", "https:"].includes(window.location.protocol)) return "https://eldaheha-api.vercel.app";
  return "";
};
const TOKEN_KEY = "eldaheha_access_token";
const $ = (id) => document.getElementById(id);
const token = () => sessionStorage.getItem(TOKEN_KEY);
let currentUser = null;
let activeCourse = null;
let playbackRenewalTimer = null;

$("year").textContent = new Date().getFullYear();

async function request(path, options = {}) {
  const base = apiBase();
  if (!base) throw new Error("اضبط رابط API من إعدادات الاتصال أولًا.");
  const headers = new Headers(options.headers || {});
  if (options.body) headers.set("Content-Type", "application/json");
  if (token()) headers.set("Authorization", `Bearer ${token()}`);
  const response = await fetch(base + path, { ...options, headers });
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
  currentUser = user;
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
    const details = document.createElement("button");
    details.type = "button";
    details.className = "quiet-btn course-open";
    details.dataset.courseId = String(course.id);
    details.textContent = "عرض الدروس ←";
    card.append(subject, title, description, meta);
    if (Number(course.price) === 0) {
      const enroll = document.createElement("button");
      enroll.type = "button";
      enroll.className = "quiet-btn course-enroll";
      enroll.dataset.courseId = String(course.id);
      enroll.textContent = "التحاق مجاني";
      card.append(enroll);
    } else {
      const paymentNote = document.createElement("small");
      paymentNote.className = "payment-note";
      paymentNote.textContent = "الدفع الإلكتروني قيد التجهيز";
      card.append(paymentNote);
    }
    card.append(details);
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
  clearTimeout(playbackRenewalTimer);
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
    const user = await request("/api/v1/auth/me");
    updateAccount(user);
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


async function openCourse(courseId, courseTitle) {
  clearTimeout(playbackRenewalTimer);
  activeCourse = Number(courseId);
  $("lesson-course-title").textContent = courseTitle;
  $("lesson-workspace").classList.remove("hidden");
  $("video-player-area").classList.add("hidden");
  const course = await request(`/api/v1/courses/${activeCourse}`);
  const canManage = currentUser && (currentUser.role === "admin" || currentUser.id === course.instructor_id);
  $("lesson-form").classList.toggle("hidden", !canManage);
  await loadLessons();
  $("lesson-workspace").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function loadLessons() {
  const list = $("lesson-list");
  list.textContent = "جاري تحميل الدروس...";
  try {
    const [lessons, course] = await Promise.all([
      request(`/api/v1/courses/${activeCourse}/lessons`),
      request(`/api/v1/courses/${activeCourse}`)
    ]);
    $("lesson-position").value = String(lessons.reduce((max, lesson) => Math.max(max, lesson.position), 0) + 1);
    list.replaceChildren();
    if (!lessons.length) {
      const empty = document.createElement("p");
      empty.className = "empty-state";
      empty.textContent = "لم تتم إضافة دروس لهذا الكورس بعد.";
      list.append(empty);
      return;
    }
    for (const lesson of lessons) {
      const item = document.createElement("article");
      item.className = "lesson-item";
      const info = document.createElement("div");
      const heading = document.createElement("strong");
      heading.textContent = `${lesson.position}. ${lesson.title}`;
      const desc = document.createElement("p");
      desc.textContent = lesson.description || (lesson.is_preview ? "درس معاينة مجاني" : "درس داخل الكورس");
      info.append(heading, desc);
      const actions = document.createElement("div");
      actions.className = "lesson-actions";
      const play = document.createElement("button");
      play.type = "button";
      play.className = "quiet-btn";
      play.textContent = "تشغيل";
      play.addEventListener("click", () => playLesson(lesson.id));
      actions.append(play);
      if (currentUser && (currentUser.role === "admin" || currentUser.id === course.instructor_id)) {
        const uploadLabel = document.createElement("label");
        uploadLabel.className = "upload-label";
        uploadLabel.textContent = "رفع فيديو";
        const upload = document.createElement("input");
        upload.type = "file";
        upload.accept = "video/mp4";
        upload.className = "lesson-upload";
        upload.addEventListener("change", () => uploadLessonVideo(lesson.id, upload));
        uploadLabel.append(upload);
        actions.append(uploadLabel);
      }
      item.append(info, actions);
      list.append(item);
    }
  } catch (error) {
    list.textContent = error.message;
  }
}

async function uploadLessonVideo(lessonId, input) {
  const file = input.files?.[0];
  if (!file) return;
  if (file.size > 500 * 1024 * 1024) {
    showStatus("حجم الفيديو أكبر من الحد المسموح (500 ميجابايت).", true);
    input.value = "";
    return;
  }
  const data = new FormData();
  data.append("file", file);
  try {
    const base = apiBase();
    if (!base) throw new Error("اضبط رابط API من إعدادات الاتصال أولًا.");
    const response = await fetch(`${base}/api/v1/lessons/${lessonId}/video`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token()}` },
      body: data
    });
    const result = await response.json().catch(() => null);
    if (!response.ok) throw new Error(result?.detail || "تعذر رفع الفيديو.");
    showStatus("تم رفع الفيديو وتشفيره في التخزين الخاص.");
    await loadLessons();
  } catch (error) {
    showStatus(error.message, true);
  } finally {
    input.value = "";
  }
}

async function requestPlaybackTicket(lessonId) {
  return request(`/api/v1/lessons/${lessonId}/playback-ticket`, { method: "POST" });
}

async function renewPlayback(video, lessonId, resumeAt = 0) {
  const ticket = await requestPlaybackTicket(lessonId);
  const restore = () => {
    if (resumeAt > 0 && Number.isFinite(resumeAt)) {
      try { video.currentTime = resumeAt; } catch {}
    }
    video.play().catch(() => {});
  };
  video.addEventListener("loadedmetadata", restore, { once: true });
  video.src = `${apiBase()}/api/v1/media/stream?token=${encodeURIComponent(ticket.token)}`;
  clearTimeout(playbackRenewalTimer);
  const refreshIn = Math.max(5000, (ticket.expires_at - Math.floor(Date.now() / 1000) - 20) * 1000);
  playbackRenewalTimer = setTimeout(() => {
    if (video.ended || !video.isConnected) return;
    const position = video.currentTime;
    renewPlayback(video, lessonId, position).catch((error) => showStatus(error.message, true));
  }, refreshIn);
}

async function playLesson(lessonId) {
  try {
    clearTimeout(playbackRenewalTimer);
    const area = $("video-player-area");
    area.replaceChildren();
    const video = document.createElement("video");
    video.controls = true;
    video.playsInline = true;
    video.preload = "metadata";
    video.referrerPolicy = "no-referrer";
    const playerFrame = document.createElement("div");
    playerFrame.className = "player-frame";
    const watermark = document.createElement("div");
    watermark.className = "video-watermark";
    const viewerId = currentUser?.id ? String(currentUser.id) : "STUDENT";
    watermark.textContent = `ELDAHEHA • ID ${viewerId} • ${new Date().toLocaleString("ar-EG")}`;
    playerFrame.append(video, watermark);
    const note = document.createElement("p");
    note.textContent = "علامة مائية ظاهرة للتقليل من إعادة النشر. لا يمكنها منع تصوير الشاشة بكاميرا خارجية.";
    area.append(playerFrame, note);
    area.classList.remove("hidden");
    area.scrollIntoView({ behavior: "smooth", block: "center" });
    await renewPlayback(video, lessonId, 0);
  } catch (error) {
    showStatus(error.message, true);
  }
}

$("course-list").addEventListener("click", async (event) => {
  const enrollButton = event.target.closest(".course-enroll");
  if (enrollButton) {
    if (!currentUser || currentUser.role !== "student") {
      showStatus("سجّل الدخول بحساب طالب أولًا للالتحاق بالكورس.", true);
      return;
    }
    try {
      const result = await request(`/api/v1/courses/${enrollButton.dataset.courseId}/enroll`, { method: "POST" });
      showStatus(result.already_enrolled ? "أنت ملتحق بهذا الكورس بالفعل." : "تم تسجيل التحاقك بالكورس المجاني.");
      enrollButton.textContent = "تم الالتحاق";
      enrollButton.disabled = true;
    } catch (error) { showStatus(error.message, true); }
    return;
  }
  const button = event.target.closest(".course-open");
  if (!button) return;
  const card = button.closest(".course-card");
  const title = card.querySelector("h3")?.textContent || "دروس الكورس";
  try { await openCourse(button.dataset.courseId, title); }
  catch (error) { showStatus(error.message, true); }
});

$("lesson-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!activeCourse) return;
  try {
    await request(`/api/v1/courses/${activeCourse}/lessons`, {
      method: "POST",
      body: JSON.stringify({
        title: $("lesson-title").value.trim(),
        description: $("lesson-description").value.trim() || null,
        position: Number($("lesson-position").value),
        is_preview: $("lesson-preview").checked
      })
    });
    $("lesson-form").reset();
    $("lesson-position").value = "1";
    showStatus("تمت إضافة الدرس.");
    await loadLessons();
  } catch (error) { showStatus(error.message, true); }
});

$("close-lessons").addEventListener("click", () => {
  $("lesson-workspace").classList.add("hidden");
  $("video-player-area").classList.add("hidden");
  clearTimeout(playbackRenewalTimer);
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


const serverInput = $("server-url");
const serverStatus = $("server-status");
if (serverInput) {
  serverInput.value = localStorage.getItem(API_BASE_KEY) || (["http:", "https:"].includes(location.protocol) ? location.origin : "");
  serverStatus.textContent = apiBase() ? `الخادم الحالي: ${apiBase()}` : "لم يتم ضبط عنوان الخادم بعد.";
}
$("server-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const raw = serverInput.value.trim();
  try {
    const parsed = new URL(raw);
    const localDevelopment = parsed.protocol === "http:" && ["localhost", "127.0.0.1"].includes(parsed.hostname);
    if ((parsed.protocol !== "https:" && !localDevelopment) || parsed.pathname !== "/" || parsed.search || parsed.hash || parsed.username || parsed.password) {
      throw new Error("استخدم عنوان HTTPS أساسيًا دون مسارات. HTTP مسموح فقط لـ localhost.");
    }
    localStorage.setItem(API_BASE_KEY, parsed.origin);
    serverStatus.classList.remove("error-text");
    loadCourses();
    restoreSession();
    serverStatus.textContent = `تم حفظ عنوان الخادم: ${parsed.origin}`;
    showStatus("تم حفظ إعداد الاتصال. سجّل الدخول من جديد إذا لزم الأمر.");
  } catch (error) {
    serverStatus.textContent = error.message || "رابط غير صالح.";
    serverStatus.classList.add("error-text");
  }
});

loadCourses();
restoreSession();

if ("serviceWorker" in navigator && window.location.protocol === "https:") {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
