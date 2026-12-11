require('dotenv').config();
const mongoose=require('mongoose');
const bcrypt=require('bcryptjs');
const {User,Inventory}=require('./models');
const groups=['A+','A-','B+','B-','AB+','AB-','O+','O-'];
(async()=>{
 if(!process.env.MONGODB_URI)throw new Error('Set MONGODB_URI to the intended production database before running setup.');
 await mongoose.connect(process.env.MONGODB_URI);
 await Inventory.bulkWrite(groups.map(bloodGroup=>({updateOne:{filter:{bloodGroup},update:{$setOnInsert:{bloodGroup,units:0,threshold:5,center:'LifePulse Central Blood Bank'}},upsert:true}})));
 const email=(process.env.ADMIN_EMAIL||'').trim().toLowerCase();
 if(email){
  if(!/^\S+@\S+\.\S+$/.test(email)||!process.env.ADMIN_NAME||!process.env.ADMIN_PHONE||!process.env.ADMIN_LOCATION)throw new Error('For the first administrator provide ADMIN_NAME, ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_PHONE, and ADMIN_LOCATION.');
  if((process.env.ADMIN_PASSWORD||'').length<12)throw new Error('ADMIN_PASSWORD must be at least 12 characters.');
  if(await User.exists({role:'admin'}))throw new Error('An administrator already exists; setup will not create another.');
  await User.create({name:process.env.ADMIN_NAME,email,password:await bcrypt.hash(process.env.ADMIN_PASSWORD,12),role:'admin',phone:process.env.ADMIN_PHONE,location:process.env.ADMIN_LOCATION});
  console.log('Initial administrator created.');
 }else console.log('No ADMIN_EMAIL supplied; inventory initialized. Provide admin variables to create the first administrator.');
 console.log('Production inventory is ready. No sample donor or patient records were created.');
 await mongoose.disconnect();
})().catch(async e=>{console.error(e.message);await mongoose.disconnect().catch(()=>{});process.exit(1)});
