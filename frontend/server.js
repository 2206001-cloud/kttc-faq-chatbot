const express = require("express");
const { createProxyMiddleware } = require("http-proxy-middleware");
const path = require("path");

const app = express();
const PORT = process.env.PORT || 3000;
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:5000";

app.use(express.static(path.join(__dirname, "public")));

app.use(
    "/api",
    createProxyMiddleware({
        target: BACKEND_URL,
        changeOrigin: true
    })
);

app.get("/admin", (req, res) => {
    res.redirect("/admin/login.html");
});

app.get("/admin/login", (req, res) => {
    res.sendFile(path.join(__dirname, "public", "admin", "login.html"));
});

app.get("/admin/:page", (req, res) => {
    const filePath = path.join(__dirname, "public", "admin", req.params.page);
    if (req.params.page.endsWith(".html")) {
        res.sendFile(filePath);
    } else {
        res.sendFile(filePath + ".html");
    }
});

app.get("/trainer", (req, res) => {
    res.redirect("/trainer/login.html");
});

app.get("/trainer/login", (req, res) => {
    res.sendFile(path.join(__dirname, "public", "trainer", "login.html"));
});

app.get("/trainer/signup", (req, res) => {
    res.sendFile(path.join(__dirname, "public", "trainer", "signup.html"));
});

app.get("/trainer/dashboard", (req, res) => {
    res.sendFile(path.join(__dirname, "public", "trainer", "dashboard.html"));
});

app.get("/chat", (req, res) => {
    res.sendFile(path.join(__dirname, "public", "chat.html"));
});

app.get("/", (req, res) => {
    res.sendFile(path.join(__dirname, "public", "index.html"));
});

app.listen(PORT, () => {
    console.log(`Frontend running on http://localhost:${PORT}`);
    console.log(`  Trainer login:    http://localhost:${PORT}/trainer/login`);
    console.log(`  Trainer signup:   http://localhost:${PORT}/trainer/signup`);
    console.log(`  Trainer dashboard:http://localhost:${PORT}/trainer/dashboard`);
    console.log(`  Admin login:      http://localhost:${PORT}/admin/login`);
    console.log(`Backend API proxy -> ${BACKEND_URL}`);
});
