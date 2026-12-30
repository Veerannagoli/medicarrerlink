from datetime import datetime, timezone
from ..extensions import db
C,S,T,I,B,D,DT,M=db.Column,db.String,db.Text,db.Integer,db.Boolean,db.Date,db.DateTime,db.Numeric(12,2)
now=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
def fk(t,nullable=False,**kw):
    return C(I,db.ForeignKey(f"{t}.id",ondelete="SET NULL" if nullable else "CASCADE"),index=True,nullable=nullable,**kw)
def req(n=150,**kw): return C(S(n),nullable=False,**kw)
def st(v): return C(S(30),nullable=False,default=v,index=True)
def table(_cls,_tn,*args,**cols):
    cols.update(__tablename__=_tn,id=C(I,primary_key=True),created_at=C(DT,nullable=False,default=now),
                updated_at=C(DT,nullable=False,default=now,onupdate=now))
    if args: cols["__table_args__"]=args
    return type(_cls,(db.Model,),cols)
U=db.UniqueConstraint
Role=table("Role","roles",name=req(30,unique=True))
User=table("User","users",role_id=C(I,db.ForeignKey("roles.id"),nullable=False,index=True),email=req(190,unique=True),mobile=C(S(15),unique=True),password_hash=req(255),status=st("active"))
JobCategory=table("JobCategory","job_categories",name=req(80,unique=True),slug=req(80,unique=True),icon=req(50),is_active=C(B,nullable=False,default=True),sort_order=C(I,default=0))
Candidate=table("Candidate","candidates",user_id=fk("users",unique=True),category_id=fk("job_categories",True),full_name=req(),photo_path=C(S(255)),date_of_birth=C(D),gender=C(S(20)),address=C(T),city=C(S(100)),state=C(S(100)),pin_code=C(S(6)),specialisation=C(S(150)),total_experience=C(db.Numeric(4,1)),current_employer=C(S(150)),expected_salary=C(M),registration_details=C(S(255)),languages=C(S(255)),summary=C(T))
CandidateEducation=table("CandidateEducation","candidate_education",candidate_id=fk("candidates"),qualification=req(),institution=req(200),graduation_year=C(I))
CandidateExperience=table("CandidateExperience","candidate_experience",candidate_id=fk("candidates"),employer_name=req(),title=req(),start_date=C(D),end_date=C(D),description=C(T))
CandidateSkill=table("CandidateSkill","candidate_skills",U("candidate_id","name"),candidate_id=fk("candidates"),name=req(80))
CandidateResume=table("CandidateResume","candidate_resumes",candidate_id=fk("candidates"),stored_name=req(100,unique=True),original_name=req(255),size_bytes=C(I,nullable=False),status=st("uploaded"))
Employer=table("Employer","employers",user_id=fk("users",unique=True),contact_person=req())
Organisation=table("Organisation","organisations",employer_id=fk("employers",unique=True),name=req(200),org_type=req(60),description=C(T),logo_path=C(S(255)),address=C(T),city=req(100,index=True),state=req(100),pin_code=C(S(6)),website=C(S(255)),contact_details=C(S(255)),established_year=C(I),status=st("pending"))
Job=table("Job","jobs",db.Index("ix_jobs_listing","status","published_at"),organisation_id=fk("organisations"),category_id=C(I,db.ForeignKey("job_categories.id"),nullable=False,index=True),title=req(200,index=True),specialisation=C(S(150)),description=C(T,nullable=False),responsibilities=C(T),qualifications=C(T),min_experience=C(I),max_experience=C(I),salary_min=C(M),salary_max=C(M),city=req(100,index=True),state=req(100),employment_type=req(30),openings=C(I,default=1),shift_details=C(S(255)),deadline=C(D,index=True),contact_info=C(S(255)),status=st("draft"),published_at=C(DT))
JobSkill=table("JobSkill","job_skills",U("job_id","name"),job_id=fk("jobs"),name=req(80))
Application=table("Application","applications",U("job_id","candidate_id"),job_id=fk("jobs"),candidate_id=fk("candidates"),status=st("submitted"),employer_response=C(T),internal_notes=C(T))
SavedJob=table("SavedJob","saved_jobs",U("job_id","candidate_id"),job_id=fk("jobs"),candidate_id=fk("candidates"))
Interview=table("Interview","interviews",application_id=fk("applications"),scheduled_at=C(DT,nullable=False),mode=C(S(40)),location=C(S(255)),status=st("scheduled"))
SubscriptionPlan=table("SubscriptionPlan","subscription_plans",name=req(80,unique=True),price=C(M),duration_days=C(I),max_active_jobs=C(I),featured_jobs=C(B,default=False),application_management=C(B,default=True),dashboard_access=C(B,default=True),is_active=C(B,default=False))
Subscription=table("Subscription","subscriptions",employer_id=fk("employers"),plan_id=C(I,db.ForeignKey("subscription_plans.id"),nullable=False,index=True),starts_at=C(DT),ends_at=C(DT,index=True),status=st("pending"))
Payment=table("Payment","payments",employer_id=C(I,db.ForeignKey("employers.id"),nullable=False,index=True),subscription_id=fk("subscriptions",True),order_id=req(100,unique=True),payment_id=C(S(100),unique=True),amount=C(M,nullable=False),currency=req(3,default="INR"),status=st("created"))
Notification=table("Notification","notifications",user_id=fk("users"),title=req(200),body=C(T),read_at=C(DT))
ContactMessage=table("ContactMessage","contact_messages",name=req(),email=req(190),mobile=C(S(15)),subject=req(200),message=C(T,nullable=False),status=st("new"))
AdminLog=table("AdminLog","admin_logs",admin_id=fk("users",True),action=req(100),target=C(S(100)),ip_address=C(S(45)))
JobReport=table("JobReport","job_reports",job_id=fk("jobs"),reporter_id=fk("users",True),reason=C(T,nullable=False),status=st("open"))
AccountVerification=table("AccountVerification","account_verifications",user_id=fk("users"),channel=req(10),token_hash=req(64,unique=True),expires_at=C(DT,nullable=False),used_at=C(DT))
PasswordResetToken=table("PasswordResetToken","password_reset_tokens",user_id=fk("users"),token_hash=req(64,unique=True),expires_at=C(DT,nullable=False),used_at=C(DT))
Job.organisation=db.relationship(Organisation); Job.category=db.relationship(JobCategory)
CATEGORIES=[("Doctors","doctors","heart-pulse"),("Nurses","nurses","bandaid"),("Diagnostics","diagnostics","activity"),("Paramedical","paramedical","truck-front"),("Pharmacy","pharmacy","capsule"),("Administration","administration","clipboard2"),("Physiotherapy","physiotherapy","person-arms-up"),("Hospital Staff","hospital-staff","hospital"),("Locum Jobs","locum-jobs","calendar-check")]
