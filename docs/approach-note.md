# DataStraw assessment approach note

I represented a brand's process as a first-class relationship and assign employees to that relationship with skills, effective dates, and capacity. Monthly roster generation uses OR-Tools CP-SAT to meet mandatory staffing while accounting for availability, approved leave, weekly offs, work hours, overlapping shifts, rest periods, and employee preferences. A second validator checks the saved draft from database records, explains coverage gaps, and blocks approval or publication until mandatory issues are resolved. Managers and pod leads keep control of edits, backup decisions, approvals, and publication.

The implementation is prepared for a Supabase and Render/Vercel deployment, but external credentials and project URLs have not been supplied. The current deployment and database are therefore pending rather than claimed as complete.
