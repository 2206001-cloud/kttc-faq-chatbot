let editId = null;
let allFaqs = [];

async function loadFAQs() {
    const response = await fetch("/api/faqs");
    const faqs = await response.json();
    allFaqs = faqs;
    renderFAQs(faqs);
}

function renderFAQs(faqs) {
    const table = document.getElementById("faqTableBody");
    table.innerHTML = "";
    faqs.forEach(faq => {
        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td>${faq.id}</td>
            <td>${faq.question}</td>
            <td>${faq.category || "-"}</td>
            <td><span class="${faq.status === 'Active' ? 'active' : 'inactive'} badge">${faq.status || "Active"}</span></td>
            <td>
                <button class="edit" onclick="editFAQ(${faq.id})">Edit</button>
                <button class="delete" onclick="deleteFAQ(${faq.id})">Delete</button>
            </td>
        `;
        table.appendChild(tr);
    });
}

function openModal() {
    document.getElementById("faqModal").style.display = "flex";
    document.getElementById("modalTitle").textContent = "Add FAQ";
    document.getElementById("faqId").value = "";
    document.getElementById("question").value = "";
    document.getElementById("answer").value = "";
    document.getElementById("category").selectedIndex = 0;
    document.getElementById("status").selectedIndex = 0;
}

function closeModal() {
    document.getElementById("faqModal").style.display = "none";
    editId = null;
}

async function saveFAQ() {
    const question = document.getElementById("question").value.trim();
    const answer = document.getElementById("answer").value.trim();
    const category = document.getElementById("category").value;
    const status = document.getElementById("status").value;
    const faqId = document.getElementById("faqId").value;

    if (!question || !answer) {
        alert("Please fill in question and answer.");
        return;
    }

    if (faqId) {
        await fetch("/api/faqs/" + faqId, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question, answer, category, status })
        });
    } else {
        await fetch("/api/faqs", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question, answer, category, status })
        });
    }

    closeModal();
    loadFAQs();
}

function editFAQ(id) {
    const faq = allFaqs.find(f => f.id === id);
    if (!faq) return;

    editId = id;
    document.getElementById("modalTitle").textContent = "Edit FAQ";
    document.getElementById("faqId").value = id;
    document.getElementById("question").value = faq.question;
    document.getElementById("answer").value = faq.answer;

    const catSelect = document.getElementById("category");
    for (let i = 0; i < catSelect.options.length; i++) {
        if (catSelect.options[i].value === faq.category) {
            catSelect.selectedIndex = i;
            break;
        }
    }

    const statusSelect = document.getElementById("status");
    for (let i = 0; i < statusSelect.options.length; i++) {
        if (statusSelect.options[i].value === faq.status) {
            statusSelect.selectedIndex = i;
            break;
        }
    }

    document.getElementById("faqModal").style.display = "flex";
}

async function deleteFAQ(id) {
    if (!confirm("Are you sure you want to delete this FAQ?")) return;

    await fetch("/api/faqs/" + id, { method: "DELETE" });
    loadFAQs();
}

document.getElementById("search").addEventListener("input", function() {
    const q = this.value.toLowerCase();
    const filtered = allFaqs.filter(f =>
        f.question.toLowerCase().includes(q) ||
        (f.category && f.category.toLowerCase().includes(q))
    );
    renderFAQs(filtered);
});

window.onload = loadFAQs;
