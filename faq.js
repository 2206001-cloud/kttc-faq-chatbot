let editId = null;

async function loadFAQs(){

const response = await fetch("/get_faqs");

const faqs = await response.json();

const table = document.getElementById("faqTableBody");

table.innerHTML = "";

faqs.forEach(faq=>{

table.innerHTML += `
<tr>

<td>${faq.id}</td>

<td>${faq.question}</td>

<td>${faq.category}</td>

<td>${faq.status}</td>

<td>

<button class="edit" onclick="editFAQ(${faq.id})">

Edit

</button>

<button class="delete" onclick="deleteFAQ(${faq.id})">

Delete

</button>

</td>

</tr>
`;

});

}

window.onload = loadFAQs;

function openModal(){

document.getElementById("faqModal").style.display="flex";

}

function closeModal(){

document.getElementById("faqModal").style.display="none";

}

async function saveFAQ(){

const question=document.getElementById("question").value;

const answer=document.getElementById("answer").value;

const category=document.getElementById("category").value;

const status=document.getElementById("status").value;

await fetch("/add_faq",{

method:"POST",

headers:{

"Content-Type":"application/json"

},

body:JSON.stringify({

question,

answer,

category,

status

})

});

closeModal();

loadFAQs();

}

function editFAQ(id){

alert("Edit function will be connected next.");

}

function deleteFAQ(id){

alert("Delete function will be connected next.");

}