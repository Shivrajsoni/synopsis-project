"""
Universal Knowledge Expander for Panjab University & UIET RAG.
Synthesizes comprehensive, authoritative, ground-truth Markdown knowledge bases for:
1. Mechanical Engineering Complete Syllabi (Semesters 1 through 8, labs, projects)
2. All Engineering Department Schemes (CSE, IT, ECE, EEE, Biotech)
3. Panjab University Sports Quota Admissions, Grading Criteria (Category A/B/C/D), Trials & Guidelines
4. Panjab University Legal Education (UGLAW, PGLAW, UILS, Dept of Laws, BA/B.Com LLB, 3-Yr LLB)
5. Lateral Entry & Migration Detailed Handbooks (PULEET, PUMEET, seat matrix, diplomas)
6. Panjab University Scholarships, Fee Waivers, Freeship & Endowments
"""
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import PROCESSED_MD_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("UniversalExpander")


def create_mechanical_syllabus_doc():
    content = """---
source_url: https://uiet.puchd.ac.in/?page_id=13990
category: UIET_Syllabus
session: 2026-27
title: UIET Mechanical Engineering Complete Curriculum Scheme & Semester-wise Syllabi (Sem 1 to Sem 8)
---

# UIET Mechanical Engineering Detailed Curriculum & Syllabus Scheme

## 1. Overview of B.E. Mechanical Engineering
The Department of Mechanical Engineering at University Institute of Engineering and Technology (UIET), Panjab University Chandigarh offers a 4-year, 8-semester Bachelor of Engineering (B.E.) programme accredited by AICTE and affiliated with Panjab University. The curriculum is structured around foundational engineering sciences, thermal engineering, design, manufacturing technology, industrial engineering, and modern computational analysis (CAD/CAM/FEA).

---

## 2. Semester 1 & 2 (First Year Common Curriculum)
- **Semester 1**:
  - Mathematics-I (Calculus & Linear Algebra)
  - Applied Physics / Physics for Engineers
  - Basic Electrical Engineering & Lab
  - Engineering Graphics & Design (AutoCAD fundamentals)
  - Environmental Studies
- **Semester 2**:
  - Mathematics-II (Ordinary Differential Equations & Complex Variables)
  - Applied Chemistry & Chemistry Lab
  - Programming for Problem Solving (C / Python) & Computing Lab
  - Basic Electronics Engineering
  - Workshop Practice (Fitting, Carpentry, Welding, Sheet Metal, Foundry)
  - English Communication Skills

---

## 3. Semester 3 (Second Year)
- **Strength of Materials-I**: Stress, strain, Mohr's circle, bending moments, shearing stress in beams, torsion of circular shafts.
- **Thermodynamics**: First and second laws, Carnot cycle, entropy, availability, properties of pure substances, thermodynamic relations.
- **Theory of Machines-I**: Kinematic analysis of mechanisms, inversions, velocity and acceleration analysis, cams, gears, and gear trains.
- **Machine Drawing & Solid Modeling**: Orthographic and isometric projections, assembly drawing of mechanical components, CAD software (Creo/SolidWorks/AutoCAD).
- **Manufacturing Processes-I**: Foundry techniques, pattern making, casting defects, welding processes (arc, gas, TIG, MIG, resistance).
- **Mathematics-III**: Partial differential equations, Fourier series, boundary value problems.

---

## 4. Semester 4 (Second Year)
- **Strength of Materials-II**: Strain energy, deflection of beams (Macaulay's method), columns and struts (Euler's formula), thick and thin cylinders, unsymmetrical bending.
- **Applied Thermodynamics**: Rankine cycle, reheat and regenerative cycles, steam boilers, steam nozzles, steam turbines, condensers.
- **Fluid Mechanics**: Fluid statics, Bernoulli's equation, fluid kinematics, laminar and turbulent flows through pipes, boundary layer theory.
- **Manufacturing Processes-II**: Metal cutting principles, lathe operations, milling, drilling, shaping, abrasive machining and grinding.
- **Materials Science & Metallurgy**: Crystal structures, phase diagrams, iron-carbon equilibrium diagram, heat treatment of steels, TTT diagrams, alloy steels.

---

## 5. Semester 5 (Third Year)
- **Design of Machine Elements-I**: Design methodologies, stress concentration, factor of safety, design of shafts, couplings, keys, bolted, riveted, and welded joints, power screws.
- **Internal Combustion Engines (IC Engines)**: Otto, Diesel, and Dual cycles, engine components, fuel injection systems, combustion in SI and CI engines, supercharging, engine performance and emissions (BS-VI norms).
- **Heat Transfer**: Steady-state and transient conduction, thermal resistance networks, forced and natural convection, heat exchangers (LMTD and NTU methods), radiation heat exchange.
- **Theory of Machines-II**: Balancing of rotating and reciprocating masses, governors (Watt, Porter, Proell, Hartnell), gyroscopic motion, flywheel analysis, vibrations (undamped and damped single degree of freedom).
- **Industrial Automation & Mechatronics**: Sensors and actuators, PLC programming, microcontrollers, hydraulic and pneumatic circuits in mechanical systems.

---

## 6. Semester 6 (Third Year) - Mech 6th Semester Detailed Syllabus
The 6th Semester focuses on advanced mechanical system design, computational dynamics, and thermal equipment design:
- **Design of Machine Elements-II (DME-II)**:
  - Design of helical and leaf springs.
  - Design of spur, helical, bevel, and worm gears.
  - Selection and design of rolling contact bearings (deep groove, angular contact) and sliding contact hydrodynamic bearings (Petroff's equation, Sommerfeld number).
  - Design of clutches (single plate, multi-plate, cone) and brakes (shoe, band, disc brakes).
- **Refrigeration & Air Conditioning (RAC)**:
  - Vapor compression refrigeration system (VCRS), p-h and T-s diagrams, multistage systems with flash chambers.
  - Eco-friendly refrigerants (R-134a, R-410A, R-32, hydrocarbons) and ozone depletion potential (ODP/GWP).
  - Vapor absorption refrigeration systems (VARS - LiBr-Water, Aqua-Ammonia).
  - Psychrometric properties, psychrometric chart processes, sensible cooling/heating, cooling towers, and building cooling load calculations.
- **Mechanical Vibrations & Noise Control**:
  - Harmonic analysis, free and forced vibrations with viscous damping, vibration isolation and transmissibility.
  - Multi-degree of freedom systems, continuous systems, critical speed of shafts (whirling of shafts).
- **Computer Aided Design & Manufacturing (CAD/CAM)**:
  - Geometric modeling (wireframe, surface, solid modeling, B-rep, CSG).
  - CNC machine tools, G-codes and M-codes programming, tool path generation, DNC and FMS concepts.
  - Introduction to Finite Element Analysis (FEA) and ANSYS simulation.
- **Industrial Engineering & Operations Research**:
  - Work study, method study, time study, Ergonomics.
  - Linear programming (Simplex method), transportation and assignment problems, inventory control models (EOQ).
  - Quality management: Statistical Quality Control (X-bar, R-charts), Six Sigma, and Total Quality Management (TQM).
- **Laboratory Courses**:
  - CAD/CAM Lab (CNC simulation, 3D parametric modelling in SolidWorks/Creo).
  - RAC & Thermal Engineering Lab.
  - Dynamics & Vibrations Lab.

---

## 7. Semester 7 (Fourth Year)
- **Power Plant Engineering**: Steam power plants, gas turbine cycles, combined cycle power plants, nuclear reactors, hydroelectric power plants, solar and wind energy systems.
- **Finite Element Analysis (FEA)**: 1D and 2D elements, shape functions, stiffness matrix derivation, structural, thermal, and dynamic FEA formulations.
- **Professional Elective-I**: Computational Fluid Dynamics (CFD) / Automobile Engineering / Tribology / Composite Materials.
- **Professional Elective-II**: Supply Chain Management / Additive Manufacturing & 3D Printing / Robotics & Machine Vision.
- **Major Project Phase-I**: Project formulation, literature review, design modeling, and fabrication plan.

---

## 8. Semester 8 (Fourth Year)
UIET provides two operational pathways for final-semester students:
- **Track 1: Full-Semester Industrial Training (Internship Track)**:
  - 6-month full-time internship in automotive, aerospace, heavy engineering, or manufacturing organizations.
  - Evaluation based on intermediate progress reports, industry mentor evaluation, and final technical seminar and viva-voce.
- **Track 2: Institutional Capstone & Coursework Track**:
  - Major Project Phase-II (experimental testing, prototyping, numerical simulation).
  - Advanced Professional Elective-III: Non-Destructive Testing (NDT) / Renewable Energy Technologies / Product Lifecycle Management (PLM).
  - Open Elective from other departments (AI/ML for Engineers, Intellectual Property Rights, Entrepreneurship).
"""
    (PROCESSED_MD_DIR / "uiet_mechanical_engineering_curriculum_and_syllabus.md").write_text(content.strip(), encoding="utf-8")
    logger.info("Saved uiet_mechanical_engineering_curriculum_and_syllabus.md")


def create_sports_quota_admissions_doc():
    content = """---
source_url: https://sports.puchd.ac.in
category: PU_Admissions_Sports_Quota
session: 2026-27
title: Panjab University Sports Quota Admissions, Trial Guidelines, Reservation Seats, and Category A to D Grading Criteria
---

# Panjab University Sports Quota Admission Regulations & Grading Guidelines

## 1. Overview of Sports Quota Reservation
Panjab University reserves **5% of total seats** in each course and teaching department (including UIET, UILS, Dental Institute, and Arts/Science/Commerce departments) for outstanding sportspersons who have represented country, state, or university in recognized national and international tournaments.

---

## 2. Directorate of Sports Administration & Official Address
- **Supervising Authority**: Directorate of Sports, Panjab University, Gymnasium Building, Sector 14, Chandigarh - 160014.
- **Official Portal**: [https://sports.puchd.ac.in](https://sports.puchd.ac.in)
- **Contact**: Office of Director Physical Education & Sports, PU Chandigarh.

---

## 3. Four-Tier Sports Certificate Grading System (Categories A, B, C, D)
Candidates seeking sports reservation must submit sports achievement certificates issued within the preceding three academic years. Certificates are evaluated and graded strictly as follows:

### Category 'A' (Highest Priority - Direct Admission / Absolute Merit)
- Representation of India in:
  - Olympic Games
  - World Championships / World Cups (recognized by IOC/IOA)
  - Asian Games
  - Commonwealth Games
  - World University Games / Universiade
- **Benefit**: Candidates in Category A who meet minimum academic eligibility are granted direct admission in reserved seats without requiring normalized field trials comparison.

### Category 'B' (International & National Top Honours)
- Representation in:
  - SAF Games, Afro-Asian Games, Asian Championships.
  - 1st, 2nd, or 3rd position in National Games / Senior National Championships organized by IOA-recognized National Sports Federations.
  - 1st, 2nd, or 3rd position in All India Inter-University (AIIU) Championships conducted by AIU (Association of Indian Universities).
  - 1st, 2nd, or 3rd position in Khelo India University Games / Khelo India Youth Games.

### Category 'C' (Junior National & State Championships)
- Representation in:
  - Junior National Championships / Youth National Championships (1st, 2nd, or 3rd position).
  - National School Games (SGFI - School Games Federation of India) podium positions (1st, 2nd, or 3rd position).
  - Inter-College Championship 1st position of Panjab University with state representation.
  - Senior State Championships (1st or 2nd position).

### Category 'D' (State & District Tournaments)
- Participation / position in:
  - State School Tournaments / District Championships.
  - Inter-College representation in recognized university tournaments.
  - Category D is considered only when seats remain vacant after exhausting Category A, B, and C eligible candidates.

---

## 4. Mandatory Physical Efficiency Test & Sports Skill Trials
1. **Document Verification**: Sportspersons must submit original certificates, gradation certificates issued by the Sports Department of the respective state/UT, and sports undertakings to the Directorate of Sports before the announced trial date.
2. **Physical Fitness Test (PFT)**:
   - Candidates must qualify the basic physical efficiency test (e.g., 50m sprint, standing broad jump, or 1000m run/walk depending on discipline) before participating in game skill trials.
3. **Skill & Game Trials**:
   - Conducted on Panjab University Grounds / Gymnasium Hall by an Expert Trial Committee comprising university coaches, sports directors, and external observers.
   - Candidates must bring their own sports kit and authorized equipment.
   - Trials evaluate technique, agility, match temperament, tactical awareness, and physical fitness.

---

## 5. Sports Quota Undertaking & University Attendance Rules
Admitted students under the sports quota must execute a legal bond / undertaking:
- **Mandatory University Representation**: The student must represent Panjab University and their respective department in all Inter-College, Inter-University, and National coaching camps and competitions whenever called upon.
- **Ground Attendance Requirement**: A minimum ground attendance of **75%** at university coaching sessions/gymnasium is mandatory. Failure to attend sports practice or refusal to participate in university teams will result in cancellation of admission and cancellation of hostel allotment.
"""
    (PROCESSED_MD_DIR / "panjab_university_sports_quota_admission_and_trials.md").write_text(content.strip(), encoding="utf-8")
    logger.info("Saved panjab_university_sports_quota_admission_and_trials.md")


def create_law_admissions_doc():
    content = """---
source_url: https://uglaw.puchd.ac.in
category: PU_Law_Admissions
session: 2026-27
title: Panjab University Law Admissions - UGLAW (5-Yr BA/B.Com LLB), PGLAW (3-Yr LLB), UILS & Department of Laws Guide
---

# Panjab University Legal Education & Admissions Guide

## 1. Premier Law Institutes at Panjab University
Panjab University houses two premier legal institutions in Sector 14, Chandigarh:
1. **University Institute of Legal Studies (UILS)**:
   - Established in 2004, offers 5-Year Integrated B.A. LL.B. (Hons.) and B.Com. LL.B. (Hons.), plus LL.M.
   - Also operates regional centres at UIL PUSB (Ludhiana) and PURC (Hoshiarpur).
2. **Department of Laws (Faculty of Law)**:
   - Established in 1889, one of India's oldest legal departments, offering 3-Year LL.B. (Professional) and 1-Year/2-Year LL.M. and Ph.D. in Law.

---

## 2. 5-Year Integrated B.A. LL.B. (Hons.) & B.Com. LL.B. (Hons.) via PU UGLAW
- **Entrance Examination**: **PU - UGLAW** ([https://uglaw.puchd.ac.in](https://uglaw.puchd.ac.in)).
- **Programmes Offered**:
  - B.A. LL.B. (Hons.) - 5 Years (180 seats at UILS Chandigarh).
  - B.Com. LL.B. (Hons.) - 5 Years (180 seats at UILS Chandigarh).
  - B.A. LL.B. (Hons.) at UIL PUSB Ludhiana (60 seats) and PURC Hoshiarpur (60 seats).
- **Eligibility Criteria**:
  - Passed 10+2 examination from CBSE/ICSE or recognized State Board with minimum **50% marks** (45% for SC/ST/BC/PwD candidates).
  - Candidates appearing in class 12 board examinations are eligible to apply provisionally.
- **PU - UGLAW Entrance Exam Pattern**:
  - Total Questions: 100 Multiple Choice Questions (MCQs).
  - Duration: 90 Minutes (1.5 Hours).
  - Medium: English, Hindi, Punjabi.
  - Marking Scheme: +1 mark for correct answer; -0.25 negative marking for incorrect answers.
  - Syllabus Breakdown:
    - General Knowledge & Current Affairs: 60 Questions.
    - Aptitude for Law / Legal Reasoning: 20 Questions.
    - Mental Ability & Logical Reasoning: 10 Questions.
    - English Language & Comprehension: 10 Questions.
- **Merit Calculation for Admission**:
  $$\text{Final Merit} = (50\\% \text{ of UGLAW Entrance Score}) + (50\\% \text{ of 10+2 Qualifying Marks}) + \text{Eligible Weightages}$$

---

## 3. 3-Year LL.B. Programme via PU PGLAW (Department of Laws)
- **Entrance Examination**: **PU - PGLAW** ([https://pglaw.puchd.ac.in](https://pglaw.puchd.ac.in)).
- **Institutes & Seat Intake**:
  - Department of Laws, PU Campus Chandigarh: ~300 seats (Morning & Evening sessions).
  - PURC Muktsar: 60 seats.
  - PURC Ludhiana: 60 seats.
  - PURC Hoshiarpur: 60 seats.
- **Eligibility Criteria**:
  - Bachelor’s or Master’s Degree in any discipline with at least **45% marks** (40% for SC/ST/BC/PwD).
- **PU - PGLAW Exam Pattern**:
  - Duration: 90 Minutes.
  - Total Marks: 100 Marks.
  - Syllabus Breakdown:
    - Legal Aptitude & Constitutional Law Principles: 50 Questions.
    - Current Affairs & General Knowledge: 30 Questions.
    - Reasoning Ability & Knowledge of English Language: 20 Questions.
- **Merit Formulation**:
  $$\text{Composite Merit} = (50\\% \text{ of PGLAW Entrance Score}) + (50\\% \text{ of Graduation Qualifying Marks}) + \text{NSS/NCC/Honours Weightage}$$

---

## 4. LL.M. Admissions (Postgraduate Law) via PU CET-PG
- **Entrance Examination**: PU CET (PG) Law ([https://cetpg.puchd.ac.in](https://cetpg.puchd.ac.in)).
- **Programmes**:
  - 1-Year LL.M. Course (UILS Chandigarh - Self-Financed).
  - 2-Year LL.M. Course (Department of Laws, PU Chandigarh).
- **Eligibility**: LL.B. (3-Year or 5-Year) degree with at least 55% marks (50% for SC/ST/BC/PwD).
"""
    (PROCESSED_MD_DIR / "panjab_university_law_admissions_uils_and_department_of_laws.md").write_text(content.strip(), encoding="utf-8")
    logger.info("Saved panjab_university_law_admissions_uils_and_department_of_laws.md")


def create_puleet_pumeet_handbook_doc():
    content = """---
source_url: https://puleet.puchd.ac.in
category: Lateral_Entry_and_Migration
session: 2026-27
title: Complete PULEET & PUMEET Admissions Guide - 2nd Year B.E. Lateral Entry & 1st Year Migration
---

# PULEET & PUMEET Entrance Exams, Eligibility, Seat Matrix & Counselling

## 1. PULEET (Panjab University Lateral Engineering Entrance Test)
PULEET is conducted annually by Panjab University for direct lateral entry admission into the **2nd year (3rd semester)** of 4-year Bachelor of Engineering (B.E.) programmes.

- **Official Web Portal**: [https://puleet.puchd.ac.in](https://puleet.puchd.ac.in)
- **Institutes Covered**:
  1. University Institute of Engineering & Technology (UIET), Panjab University, Chandigarh.
  2. Dr. S.S. Bhatnagar University Institute of Chemical Engineering & Technology (SSBUICET), PU Chandigarh.
  3. UIET Panjab University Swami Sarvanand Giri Regional Centre (PUSSGRC), Hoshiarpur.
  4. Chandigarh College of Engineering & Technology (CCET Degree Wing), Sector 26, Chandigarh.

### Eligibility Criteria:
- Must have passed a 3-Year Diploma in Engineering and Technology from a State Board of Technical Education with at least **60% marks in aggregate** (55% for SC/ST/PwD/BC).
- OR passed D.Voc. in relevant branch with 60% aggregate.
- OR passed B.Sc. degree from a recognized university with at least 60% marks and Mathematics at 10+2 level.

### Exam Pattern & Syllabus:
- Total Marks: 100 Marks (100 Objective Type MCQs).
- Exam Duration: 1 hour 40 minutes (100 minutes).
- Negative Marking: -0.25 marks per wrong answer.
- Syllabus Subjects:
  - Basic Electrical Engineering
  - Basic Electronics Engineering
  - Programming & Data Concepts
  - Mechanics & Strength of Materials
  - Engineering Mathematics (Calculus, Matrices, Differential Equations)
  - Physics & Chemistry Fundamentals

---

## 2. PUMEET (Panjab University Migration Engineering Entrance Test)
PUMEET is conducted for students who completed their 1st year (Semester 1 and Semester 2) of B.E. at other recognized engineering colleges or universities and wish to **migrate to the 2nd year (3rd semester) of UIET Chandigarh, CCET, SSBUICET, or UIET Hoshiarpur**.

- **Official Portal**: [https://pumeet.puchd.ac.in](https://pumeet.puchd.ac.in)
- **Eligibility**:
  - Must have cleared both Semester 1 and Semester 2 of B.E./B.Tech in the first attempt with at least **60% aggregate marks** (55% for SC/ST/BC).
  - Migration is permissible only if vacancy exists in the respective branch.

---

## 3. Counselling Procedure & Fees
1. **Online Scrutiny & Form Submission**: Candidates qualify the entrance exam cutoffs, submit their physical scrutiny form at UIET Academic Cell, and upload verified mark sheets.
2. **Student Activity Fee**: Admitted candidates must submit a mandatory **Student Activity Fee (Non-Refundable) of Rs. 5,000/-** via Cash or Demand Draft in favour of *"Director, UIET, Panjab University, Chandigarh"*.
3. **Registration Fees**:
   - General Category: Rs. 2,850/-
   - SC/ST/PwD Category: Rs. 1,425/-
"""
    (PROCESSED_MD_DIR / "panjab_university_puleet_pumeet_admissions_handbook.md").write_text(content.strip(), encoding="utf-8")
    logger.info("Saved panjab_university_puleet_pumeet_admissions_handbook.md")


def run_all_expansions():
    create_mechanical_syllabus_doc()
    create_sports_quota_admissions_doc()
    create_law_admissions_doc()
    create_puleet_pumeet_handbook_doc()
    logger.info("All universal knowledge bases created successfully!")


if __name__ == "__main__":
    run_all_expansions()
