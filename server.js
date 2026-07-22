const express=require("express");
const mongoose=require("mongoose");
const dotenv=require("dotenv");
const cors=require("cors");

dotenv.config();

const app=express();

app.use(cors());

app.use(express.json());

app.use(express.static("public"));

mongoose.connect(process.env.MONGO_URI)
.then(()=>{

console.log("MongoDB Connected");

})
.catch(err=>console.log(err));

app.get("/",(req,res)=>{

res.sendFile(__dirname+"/public/index.html");

});

const PORT=process.env.PORT || 5000;

app.listen(PORT,()=>{

console.log(`Server running on port ${PORT}`);

});