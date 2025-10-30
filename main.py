import gradio as gr
import pandas as pd
import random
import string
import qrcode
import os
from fpdf import FPDF
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from collections import deque
from datetime import datetime
import math

# --- Constants ---
# It's good practice to keep secrets like passwords outside the code.
# For this example, it's here, but for production, use environment variables.
ADMIN_EMAIL = "examcenter.mrcet@gmail.com"  # Your admin Gmail
APP_PASSWORD = "yvabieoeslysipfx"   # Your Gmail App Password

# --- Global DataFrames ---
# Initialize as None, they will be loaded via the UI.
students_df = None
rooms_df = None
otp_store = {}

# ------------------ Utility Functions ------------------

def sanitize(text):
    """
    Sanitizes text for PDF generation to prevent encoding errors.
    """
    try:
        # A more robust way to handle special characters for FPDF
        return str(text).encode('latin-1', 'replace').decode('latin-1')
    except (AttributeError, TypeError):
        return str(text)

def generate_otp():
    """Generates a 6-digit numeric OTP."""
    return "".join(random.choices(string.digits, k=6))

def send_email_otp(to_email, otp):
    """
    Sends an OTP to the specified email address using Gmail's SMTP server.
    """
    try:
        msg = MIMEMultipart()
        msg["From"] = ADMIN_EMAIL
        msg["To"] = to_email
        msg["Subject"] = "Your OTP for Exam Portal Login"
        body = f"Your One-Time Password (OTP) for the MRCET Exam Portal is: {otp}"
        msg.attach(MIMEText(body, "plain"))

        # Connect to Gmail's SMTP server
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()  # Secure the connection
            server.login(ADMIN_EMAIL, APP_PASSWORD)
            server.send_message(msg)
        return True, "OTP sent successfully."
    except smtplib.SMTPAuthenticationError:
        return False, "Authentication failed. Check your email and app password."
    except Exception as e:
        return False, f"Failed to send email: {e}"

# ------------------ PDF Generation ------------------

def generate_hall_ticket_pdf(df):
    """
    Generates a PDF file containing hall tickets for the students in the DataFrame,
    with a border, larger logo, and colored title.
    """
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    logo_path = "college_logo.png"
    instructions = [
        "Valid ID Required: Bring your college ID card for verification.",
        "No Electronic Devices: Mobile phones/smartwatches prohibited (switch off before entry).",
        "Time Management: Exams start promptly; latecomers beyond 30 minutes forfeit entry.",
        "Answer Sheet Rules: Use only blue/black ballpoint pens; mark answers clearly.",
        "No Material Sharing: Strictly individual work; any collaboration incurs penalty.",
        "Submit Before Leaving: Return answer sheets before leaving the exam hall.",
        "Malpractice Consequences: Violations lead to cancellation and disciplinary action."
    ]

    for _, student in df.iterrows():
        pdf.add_page()
        
        # --- Add Border ---
        pdf.rect(10.0, 10.0, 190.0, 277.0)
        
        # --- Header ---
        if os.path.exists(logo_path):
            # Increased logo size
            pdf.image(logo_path, x=12, y=12, w=30)

        # Set color to red and increase font size for the title
        pdf.set_text_color(255, 0, 0)
        pdf.set_font("Arial", "B", 14)
        pdf.cell(0, 7, "MALLA REDDY COLLEGE OF ENGINEERING AND TECHNOLOGY", ln=True, align="C")
        # Reset color to black for subsequent text
        pdf.set_text_color(0, 0, 0)

        pdf.set_font("Arial", "", 9)
        pdf.cell(0, 5, "(An Autonomous Institution, Approved by AICTE, New Delhi & Affiliated to JNTUH)", ln=True, align="C")
        pdf.cell(0, 5, "MRCET CAMPUS Accredited by NBA & NAAC with 'A+' Grade, Maisammaguda, Dhulapally,", ln=True, align="C")
        pdf.cell(0, 5, "Secunderabad - 500100", ln=True, align="C")
        pdf.set_font("Arial", "B", 12)
        pdf.cell(0, 10, "EXAM HALL TICKET", ln=True, align="C")
        pdf.ln(10)

        # --- Student Details and QR Code ---
        details_y_start = pdf.get_y()
        
        # --- Details Table ---
        pdf.set_font("Arial", "B", 11)
        
        details = {
            "Name:": student['Name'],
            "Roll Number:": student['Roll Number'],
            "Branch:": student['Branch'],
            "Subject Code:": "", 
            "Room:": student.get('Room', 'Not Available'),
            "Seat Number:": student.get('Seat', 'N/A'),
            "Exam Date:": "Not Available"
        }
        
        col1_width = 35
        col2_width = 100
        
        for label, value in details.items():
            pdf.cell(col1_width, 10, label, border=0)
            pdf.set_font("Arial", "", 11)
            pdf.cell(col2_width, 10, sanitize(str(value)), border=0)
            pdf.ln()
            pdf.set_font("Arial", "B", 11)

        # --- QR Code (Positioned next to details) ---
        qr_data = f"Name: {student['Name']}\nRoll No: {student['Roll Number']}\nRoom: {student.get('Room', 'N/A')}"
        qr_img = qrcode.make(qr_data)
        qr_path = f"temp_qr_{student['Roll Number']}.png"
        qr_img.save(qr_path)
        pdf.image(qr_path, x=150, y=details_y_start, w=40)
        os.remove(qr_path)
        
        pdf.set_y(pdf.get_y() + 15)

        # --- Instructions Box ---
        pdf.set_font("Arial", "B", 11)
        pdf.cell(0, 10, "Instructions to the Candidate:", ln=True, border=1)
        pdf.set_font("Arial", "", 10)
        for i, line in enumerate(instructions):
            pdf.multi_cell(0, 5, f"{i+1}. {sanitize(line)}", border='LR', align='L')
        pdf.cell(0,1, "", border='T', ln=1) # Bottom border for the box

    output_path = "Generated_Hall_Tickets.pdf"
    pdf.output(output_path)
    return output_path

def generate_branch_wise_seating_pdf(df):
    """
    Generates a detailed seating plan PDF, with all branches compiled into a single document.
    """
    if 'Branch' not in df.columns or df['Branch'].isnull().all():
        return None

    pdf = FPDF()
    pdf.add_page()
    
    sorted_branches = sorted([b for b in df["Branch"].unique() if b])

    for branch in sorted_branches:
        branch_df = df[df['Branch'] == branch].sort_values('Roll Number')
        
        # Check if there's enough space for the header and at least a few rows
        if pdf.get_y() > 250: # A safe margin from the bottom of an A4 page (297mm)
            pdf.add_page()

        pdf.set_font("Arial", "B", 16)
        pdf.cell(0, 10, f"Seating Plan for Branch: {sanitize(branch)}", ln=True, align="C")
        pdf.ln(5)
        
        # Table Header
        pdf.set_font("Arial", "B", 10)
        pdf.cell(40, 7, "Roll Number", border=1, align='C')
        pdf.cell(80, 7, "Name", border=1, align='C')
        pdf.cell(35, 7, "Room", border=1, align='C')
        pdf.cell(35, 7, "Seat", border=1, align='C')
        pdf.ln()

        # Table Body
        pdf.set_font("Arial", "", 10)
        for _, student in branch_df.iterrows():
            # Check for page break before printing a row
            if pdf.get_y() > 270:
                pdf.add_page()
                # Reprint header
                pdf.set_font("Arial", "B", 10)
                pdf.cell(40, 7, "Roll Number", border=1, align='C')
                pdf.cell(80, 7, "Name", border=1, align='C')
                pdf.cell(35, 7, "Room", border=1, align='C')
                pdf.cell(35, 7, "Seat", border=1, align='C')
                pdf.ln()
                pdf.set_font("Arial", "", 10)

            pdf.cell(40, 7, sanitize(student['Roll Number']), border=1)
            pdf.cell(80, 7, sanitize(student['Name']), border=1)
            pdf.cell(35, 7, sanitize(student.get('Room', 'N/A')), border=1)
            pdf.cell(35, 7, sanitize(student.get('Seat', 'N/A')), border=1)
            pdf.ln()
        
        # Add some space after each branch table
        pdf.ln(10)

    output_path = "Branch_Wise_Seating_Plan.pdf"
    pdf.output(output_path)
    return output_path

def generate_branch_wise_summary_pdf(df):
    """
    Generates a PDF summarizing the seating plan, grouped by branch.
    This is the "Abstract of Seating Plan" format.
    """
    if 'Branch' not in df.columns or df['Branch'].isnull().all():
        return None

    pdf = FPDF()
    logo_path = "college_logo.png"
    naac_logo_path = "naac_logo.png"
    df['Roll Number'] = df['Roll Number'].astype(str)
    sorted_branches = sorted([b for b in df["Branch"].unique() if b])

    for branch in sorted_branches:
        pdf.add_page()
        
        if os.path.exists(logo_path):
            pdf.image(logo_path, x=10, y=8, w=25)
        
        pdf.set_font("Arial", "B", 12)
        pdf.cell(0, 6, "MALLA REDDY COLLEGE OF ENGINEERING & TECHNOLOGY", ln=True, align="C")
        pdf.set_font("Arial", "", 9)
        pdf.cell(0, 5, "(Autonomous Institution - UGC, Govt. of India)", ln=True, align="C")
        pdf.cell(0, 5, "Recognized under 2(f) and 12(B) of UGC ACT 1956", ln=True, align="C")
        pdf.cell(0, 5, "(Affiliated to JNTUH, Hyderabad, Approved by AICTE - Accredited by NBA & NAAC - 'A' Grade - ISO 9001:2008 Certified)", ln=True, align="C")
        pdf.set_font("Arial", "B", 10)
        pdf.cell(0, 5, "III YEAR II SEM REGULAR EXAMINATIONS", ln=True, align="C")
        
        if os.path.exists(naac_logo_path):
            pdf.image(naac_logo_path, x=pdf.w - 35, y=8, w=25)

        pdf.ln(5)
        pdf.line(10, pdf.get_y(), pdf.w - 10, pdf.get_y())
        pdf.ln(5)

        pdf.set_font("Arial", "B", 11)
        pdf.cell(0, 7, "ABSTRACT OF SEATING PLAN - BRANCH WISE", ln=True, align="C")
        
        current_date = datetime.now().strftime("%d/%m/%Y")
        pdf.set_font("Arial", "", 10)
        pdf.cell(pdf.w / 2, 7, f"Date: {current_date}")
        pdf.cell(pdf.w / 2, 7, "Time: 10:00 AM TO 01:00 PM", ln=True, align="R")
        
        pdf.set_font("Arial", "B", 11)
        pdf.cell(0, 7, sanitize(branch.upper()), ln=True)
        pdf.ln(2)

        branch_df = df[df['Branch'] == branch]
        branch_total = len(branch_df)

        pdf.set_font("Arial", "B", 10)
        pdf.cell(80, 7, "REGD NO.", border=1, align='C')
        pdf.cell(80, 7, "ROOM NO.", border=1, align='C')
        pdf.cell(30, 7, "NO. OF STUDENT", border=1, align='C')
        pdf.ln()

        room_groups = branch_df.groupby('Room')
        pdf.set_font("Arial", "", 10)
        for room, group in room_groups:
            count = len(group)
            min_roll = group['Roll Number'].min()
            max_roll = group['Roll Number'].max()
            roll_range = f"{min_roll} to {max_roll}" if min_roll != max_roll else min_roll
            pdf.cell(80, 7, sanitize(roll_range), border=1)
            pdf.cell(80, 7, sanitize(str(room)), border=1)
            pdf.cell(30, 7, str(count), border=1, align='C')
            pdf.ln()

        pdf.set_font("Arial", "B", 10)
        pdf.cell(160, 7, "Total", border=1, align='R')
        pdf.cell(30, 7, str(branch_total), border=1, align='C')

    output_path = "Branch_Wise_Summary.pdf"
    pdf.output(output_path)
    return output_path

# ------------------ Core Logic (FIXED) ------------------

def assign_rooms(students, rooms):
    """
    Assigns students to rooms sequentially, grouped by their branch.
    """
    students_copy = students.copy()
    rooms_copy = rooms.copy()

    # Create an ordered list of all available seat identifiers
    available_seats = []
    sorted_rooms = rooms_copy.sort_values('Room').reset_index(drop=True)
    for _, room in sorted_rooms.iterrows():
        try:
            capacity = int(room["Capacity"])
        except (ValueError, TypeError):
            capacity = 0
        for i in range(1, capacity + 1):
            available_seats.append(f"{room['Room']}-{i}")
    
    # Sort students by branch first, then by roll number
    students_sorted = students_copy.sort_values(['Branch', 'Roll Number']).reset_index(drop=True)

    # Assign seats
    num_students = len(students_sorted)
    num_seats_to_assign = min(num_students, len(available_seats))

    students_sorted['Seat'] = "Not Assigned"
    if num_seats_to_assign > 0:
        students_sorted.loc[:num_seats_to_assign-1, 'Seat'] = available_seats[:num_seats_to_assign]
    
    students_sorted["Room"] = students_sorted["Seat"].apply(lambda x: x.split('-')[0] if x != 'Not Assigned' else 'Not Assigned')

    # Merge back to original dataframe to keep original order
    students = students.merge(students_sorted[['Roll Number', 'Seat', 'Room']], on='Roll Number', how='left')
    
    # Clean up merge columns
    if 'Seat_y' in students.columns:
        students['Seat'] = students['Seat_y']
        students.drop(columns=['Seat_x', 'Seat_y'], inplace=True)
    if 'Room_y' in students.columns:
        students['Room'] = students['Room_y']
        students.drop(columns=['Room_x', 'Room_y'], inplace=True)

    return students

# ------------------ Gradio Functions ------------------

def request_otp(email):
    if not isinstance(email, str) or email.strip().lower() != ADMIN_EMAIL.lower():
        return "❌ Unauthorized email address."
    otp = generate_otp()
    otp_store[email.strip().lower()] = otp
    success, message = send_email_otp(email.strip(), otp)
    return f"✅ {message}" if success else f"❌ {message}"

def verify_admin(email, otp):
    if otp_store.get(email.strip().lower()) == otp.strip():
        del otp_store[email.strip().lower()]
        return "✅ Verification Successful!", gr.update(visible=True)
    return "❌ Invalid OTP. Please try again.", gr.update(visible=False)

def upload_student_file(file):
    global students_df
    if file is None: 
        students_df = None
        return "⚠️ No file provided."
    
    temp_df = None
    try:
        try:
            # Explicitly set the separator to handle parsing issues
            temp_df = pd.read_csv(file.name, encoding='utf-8', sep=',')
        except UnicodeDecodeError:
            temp_df = pd.read_csv(file.name, encoding='latin-1', sep=',')
    except Exception as e:
        students_df = None
        return f"❌ Error reading file: {e}"

    if temp_df is None or temp_df.empty:
        students_df = None
        return "❌ Error: The uploaded student file is empty or could not be read."

    temp_df.columns = temp_df.columns.str.strip()
    required_cols = ["Roll Number", "Name", "Branch"]
    if not all(col in temp_df.columns for col in required_cols):
        students_df = None
        return f"❌ Invalid student file. Missing required columns. Found: {list(temp_df.columns)}"
    
    students_df = temp_df
    return f"✅ Student file uploaded with {len(students_df)} records."

def upload_room_file(file):
    global rooms_df
    if file is None: 
        rooms_df = None
        return "⚠️ No file provided."
        
    temp_df = None
    try:
        try:
            # Explicitly set the separator to handle parsing issues
            temp_df = pd.read_csv(file.name, encoding='utf-8', sep=',')
        except UnicodeDecodeError:
            temp_df = pd.read_csv(file.name, encoding='latin-1', sep=',')
    except Exception as e:
        rooms_df = None
        return f"❌ Error reading file: {e}"

    if temp_df is None or temp_df.empty:
        rooms_df = None
        return "❌ Error: The uploaded room file is empty or could not be read."

    temp_df.columns = temp_df.columns.str.strip()
    if "Room" not in temp_df.columns or "Capacity" not in temp_df.columns:
        rooms_df = None
        return f"❌ Invalid room file. Must contain 'Room' and 'Capacity' columns. Found: {list(temp_df.columns)}"
    
    rooms_df = temp_df
    return f"✅ Room file uploaded with {len(rooms_df)} rooms."

def process_and_generate_files():
    """
    Main processing function: assigns rooms and generates all required PDF files.
    """
    global students_df
    if students_df is None or rooms_df is None:
        return "⚠️ Please upload student and room files first.", None, None, None
    
    try:
        assigned_df = assign_rooms(students_df, rooms_df)
        students_df = assigned_df

        hall_tickets_path = generate_hall_ticket_pdf(students_df)
        branch_summary_path = generate_branch_wise_summary_pdf(students_df)
        branch_seating_path = generate_branch_wise_seating_pdf(students_df)

        return "✅ All files generated successfully!", hall_tickets_path, branch_summary_path, branch_seating_path
    except Exception as e:
        return f"❌ An error occurred during processing: {str(e)}", None, None, None

def get_student_hall_ticket(roll_number):
    """Fetches and generates a hall ticket for a single student."""
    if students_df is None:
        return None, "Admin has not generated the seating plan yet."
    
    if not roll_number:
        return None, "Please enter your roll number."

    students_df['Roll Number'] = students_df['Roll Number'].astype(str)
    student_data = students_df[students_df["Roll Number"].str.strip().str.lower() == roll_number.strip().lower()]

    if student_data.empty:
        return None, f"No student found with Roll Number: {roll_number}"
    
    if student_data.iloc[0].get('Room', 'Not Assigned') == 'Not Assigned':
        return None, "Your room has not been assigned yet. Please check back later."

    ticket_path = generate_hall_ticket_pdf(student_data)
    return ticket_path, "✅ Hall ticket generated successfully!"

# ------------------ Gradio UI ------------------

with gr.Blocks(theme=gr.themes.Soft(), css="#main-title {text-align: center;}") as demo:
    gr.Markdown("🎓 **MRCET Hall Ticket & Seating Generator**", elem_id="main-title")
    
    with gr.Tabs():
        with gr.TabItem("🛡️ Admin Portal"):
            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("### 1. Admin Verification")
                    admin_email = gr.Textbox(label="Enter Admin Email", value=ADMIN_EMAIL)
                    otp_status = gr.Textbox(label="Status", interactive=False)
                    otp_btn = gr.Button("📧 Send OTP", variant="secondary")
                    otp_input = gr.Textbox(label="Enter OTP", type="password")
                    verify_btn = gr.Button("✅ Verify OTP", variant="primary")

                with gr.Column(scale=2):
                    admin_panel = gr.Column(visible=False)
                    with admin_panel:
                        gr.Markdown("### 2. Upload Data Files")
                        with gr.Row():
                            student_file_upload = gr.File(label="Upload Students CSV", file_types=[".csv"])
                            room_file_upload = gr.File(label="Upload Rooms CSV", file_types=[".csv"])
                        
                        upload_status = gr.Textbox(label="File Upload Status", interactive=False)

                        gr.Markdown("### 3. Generate & Download")
                        process_status = gr.Textbox(label="Processing Status", interactive=False)
                        process_btn = gr.Button("⚙️ Generate All Files", variant="primary")

                        with gr.Row():
                            hall_tickets_download = gr.File(label="📥 Download All Hall Tickets", interactive=False)
                            branch_summary_download = gr.File(label="📊 Download Abstract of Seating Plan", interactive=False)
                            branch_seating_download = gr.File(label="📋 Download Branch-Wise Seating Plan", interactive=False)


        with gr.TabItem("🎓 Student Portal"):
            gr.Markdown("### Download Your Hall Ticket")
            student_roll = gr.Textbox(label="Enter Your Full Roll Number")
            get_ticket_btn = gr.Button("🧾 Get Hall Ticket", variant="primary")
            student_status = gr.Textbox(label="Status", interactive=False)
            hall_ticket_file = gr.File(label="📄 Your Hall Ticket (PDF)")

    # --- Event Handlers ---
    otp_btn.click(request_otp, inputs=[admin_email], outputs=[otp_status])
    verify_btn.click(verify_admin, inputs=[admin_email, otp_input], outputs=[otp_status, admin_panel])

    student_file_upload.change(upload_student_file, inputs=[student_file_upload], outputs=[upload_status])
    room_file_upload.change(upload_room_file, inputs=[room_file_upload], outputs=[upload_status])
    
    process_btn.click(
        process_and_generate_files,
        inputs=None,
        outputs=[process_status, hall_tickets_download, branch_summary_download, branch_seating_download]
    )

    get_ticket_btn.click(
        get_student_hall_ticket,
        inputs=[student_roll],
        outputs=[hall_ticket_file, student_status]
    )

if __name__ == "__main__":
    demo.launch(debug=True)
