from pydantic import BaseModel, EmailStr, Field
class Register(BaseModel):
    name:str=Field(min_length=2,max_length=120); email:EmailStr; password:str=Field(min_length=8,max_length=128); phone:str|None=Field(default=None,min_length=8,max_length=16,pattern=r"^\+[1-9]\d{6,14}$")
class Login(BaseModel):
    email:EmailStr; password:str
class ComplaintIn(BaseModel):
    title:str=Field(min_length=5,max_length=180); description:str=Field(min_length=10,max_length=5000)
    category:str; address:str=Field(min_length=4,max_length=300)
    latitude:float|None=None; longitude:float|None=None
class DuplicateCheck(BaseModel):
    title:str=Field(min_length=5,max_length=180); description:str=Field(min_length=10,max_length=5000)
    category:str
class StatusIn(BaseModel):
    status:str; note:str=""
class AssignIn(BaseModel):
    staff_id:int
