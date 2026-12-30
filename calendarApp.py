import tkinter as tk
from tkinter import ttk
from calendar import monthrange
import os
import datetime
from threading import Thread
from autoReg import AutoRegistor, load_user_info, discover_user_profiles
from dataExtract import DataExtractor # Ensure this is the correct import path for your data extraction function
import logging
import argparse

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class CalendarApp:
    def __init__(self, args):
        self.root = tk.Tk()

        self.year = datetime.date.today().year
        self.months = []  # List of (year, month) tuples from availability data
        self.month_index = 0  # Current month index
        self.month = datetime.date.today().month  # Numerical month (updated in load_availability_data)
        self.selected_dates = []  # List to store selected dates
        self.buttons = {}  # Dictionary to store date buttons/labels
        self.selected_label = None
        self.main_frame = tk.Frame(self.root)
        self.main_frame.pack(expand=True, pady=5)
        self.refreshing_data = False
        self.registering = False
        self.last_refreshed_time = str(datetime.datetime.now()).split(".")[0]
        self.monthDict = {
            1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June",
            7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December"
        }
        self.inv_monthDict = {self.monthDict[k]: k for k in self.monthDict.keys()}
        
        # Equipment dictionary
        self.equipment_dict = {
            0: ["ProtoMAX abrasive waterjet cutting machine", "https://innowingwaterjet.ycb.me"],
            1: ["CNC milling machine", "https://innowingcncmilling.ycb.me"]
        }
        
        # Command-line arguments
        self.debug = args.debug
        self.non_headless = args.non_headless

        # Checkbox variables
        self.waterjet_var = tk.IntVar(value=1)
        self.cnc_var = tk.IntVar(value=0)
        
        # Initialize headless variable: 1 if headless (non_headless is False), 0 if visible
        self.headless_var = tk.IntVar(value=0 if self.non_headless else 1)

        # User profile selection variables
        self.user_profiles = {}
        self.selected_profile_var = tk.StringVar(value="")
        self._reload_profiles()

        # Initialize DataExtractor without blocking window startup
        self.extractor = DataExtractor()
        self.date_multiple_data = {}
        self.availability_data = {}
        
        # Initialize AutoRegistor
        self.registor = AutoRegistor(args)
        
        # Set up window and styles
        self.root.title(f"Auto Booking - {self.monthDict[self.month]} {self.year}")
        self.root.geometry("450x540")
        self.root.resizable(False, False)  # Fix window size
        
        # Create styles for rounded square buttons and labels
        style = ttk.Style()
        style.configure("Rounded.TButton",
                        borderwidth=2,
                        relief="flat",
                        background="#90EE90",  # Green for available
                        padding=6,
                        font=("Arial", 10))
        style.configure("Bold.TButton",
                        borderwidth=2,
                        relief="flat",
                        background="#90EE90",  # Green for available
                        padding=6,
                        font=("Arial", 10, 'bold'))
        style.configure("Selected.TButton",
                        borderwidth=2,
                        relief="sunken",
                        background="#A9A9A9",  # Dull grayish-blue for selected
                        padding=6,
                        font=("Arial", 10))
        style.map("Rounded.TButton",
                  background=[("active", "#87CEEB")])  # Blue for hover
        style.map("Bold.TButton",
                  background=[("active", "#87CEEB")])  # Blue for hover
        style.map("Selected.TButton",
                  background=[("active", "#87CEEB")])  # Blue for hover
        
        # Style for unavailable dates (labels)
        self.unavailable_style = {
            "background": "#D3D3D3",  # Gray for unavailable
            "font": ("Arial", 10),
            "width": 5,
            "borderwidth": 2,
            "relief": "flat"
        }
        
        # Initial calendar setup
        self.update_calendar()

        # Start the Tkinter main loop and fetch availability in background
        icon_path = os.path.join(os.path.dirname(__file__), "autoReg_icon.ico")
        if os.path.exists(icon_path):
            self.root.iconbitmap(icon_path)
        self.root.after(0, self.refresh_data)
        self.root.mainloop()

    def _reload_profiles(self):
        self.user_profiles = discover_user_profiles()
        current = self.selected_profile_var.get()
        if current in self.user_profiles:
            return
        if self.user_profiles:
            self.selected_profile_var.set(next(iter(self.user_profiles)))
        else:
            self.selected_profile_var.set("")

    def extract_data(self):
        self.date_data = self.extractor.extractMultipleData()  # Call the data extraction function

    def load_availability_data(self):
        # Check equipment selection
        try:
            if self.waterjet_var.get():
                equipment = 0  # ProtoMAX Waterjet
            elif self.cnc_var.get():
                equipment = 1  # CNC Milling
            else:
                logging.warning("Please select an equipment (ProtoMAX Waterjet or CNC Milling).")
                return
        except AttributeError as e:
            logging.error(f"Error in equipment selection: {e}")
            logging.info("Defaulting to ProtoMAX Waterjet.")
            equipment = 0  # Default to ProtoMAX Waterjet if selection fails

        if not self.date_multiple_data or not self.date_multiple_data.get(equipment):
            logging.warning("data cannot be obtained, using empty availability data.")
            self.months = []
            self.month_index = 0
            today = datetime.date.today()
            self.year, self.month = today.year, today.month
            return {}
        # Get list of months
        self.months = list(self.date_multiple_data[equipment].keys())
        if not self.months:
            logging.warning("No months found in the data obtained, using empty availability data.")
            self.month_index = 0
            today = datetime.date.today()
            self.year, self.month = today.year, today.month
            return {}
        # Set initial month
        self.month_index = 0
        self.year, self.month = self.months[0]
        return self.date_multiple_data[equipment]

    def update_calendar(self):
        # Clear existing widgets in main_frame
        for widget in self.main_frame.winfo_children():
            widget.destroy()

        # Update window title
        has_data = bool(self.months)
        if has_data:
            self.year, self.month = self.months[self.month_index]
        else:
            today = datetime.date.today()
            self.year, self.month = today.year, today.month
        current_month_name = self.monthDict[self.month]
        self.root.title(f"Auto Booking - {current_month_name} {self.year}")

        # Header: Month and Year
        header = tk.Label(self.main_frame, text=f"{current_month_name} {self.year}", font=("Arial", 14, "bold"))
        header.grid(row=0, column=0, columnspan=7, pady=3)

        # Days of the week, starting with Sunday
        days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
        for i, day in enumerate(days):
            tk.Label(self.main_frame, text=day, font=("Arial", 10)).grid(row=1, column=i, padx=5)

        # Get first day of the month and number of days
        first_day, num_days = monthrange(self.year, self.month)
        # Adjust first_day for Sunday start (calendar.monthrange: 0=Monday, 6=Sunday)
        first_day = (first_day + 1) % 7  # Shift so 0=Sunday, 1=Monday, ..., 6=Saturday
        row = 2
        col = first_day

        # Clear previous buttons
        self.buttons.clear()

        # Get availability for current month
        availability = self.availability_data.get((self.year, self.month), [False])

        # Create date buttons or labels
        for day in range(1, num_days + 1):
            # Determine if date is available
            is_available = availability[day] if day < len(availability) else False
            if is_available:
                # Available dates: Use ttk.Button with hover and click
                style_name = "Selected.TButton" if day in self.selected_dates else "Rounded.TButton"
                btn = ttk.Button(
                    self.main_frame,
                    text=str(day),
                    width=4,
                    style=style_name,
                    command=lambda d=day: self.toggle_date(d)
                )
                # Bind hover events
                btn.bind("<Enter>", lambda event, d=day: self.on_enter(d))
                btn.bind("<Leave>", lambda event, d=day: self.on_leave(d))
                btn.grid(row=row, column=col, padx=2, pady=2)
                self.buttons[day] = btn
            else:
                # Unavailable dates: Use tk.Label, no hover or click
                lbl = tk.Label(
                    self.main_frame,
                    text=str(day),
                    **self.unavailable_style
                )
                lbl.grid(row=row, column=col, padx=2, pady=2)
                self.buttons[day] = lbl
            col += 1
            if col > 6:  # New row after Saturday
                col = 0
                row += 1

        # Month navigation button
        button_text = "Next Month" if self.month_index < len(self.months) - 1 else "Previous Month"
        button_command = self.next_month if self.month_index < len(self.months) - 1 else self.previous_month

        month_button = ttk.Button(
            self.main_frame,
            text=button_text,
            style="Rounded.TButton",
            command=button_command
        )
        month_button.grid(row=row + 1, column=5, columnspan=2, pady=(2,10))

        if len(self.months) <= 1:
            month_button.config(state=tk.DISABLED)

        # Note about availability, centered with smaller font
        if has_data:
            note_label = tk.Label(self.main_frame, text="Green: Available, Gray: Unavailable", font=("Arial", 8))
        elif self.refreshing_data:
            note_label = tk.Label(self.main_frame, text="Loading availability...", fg="blue", font=("Arial", 8))
        else:
            note_label = tk.Label(self.main_frame, text="Could not load availability — click Refresh to retry", fg="red", font=("Arial", 8))
        note_label.grid(row=row + 1, column=0, columnspan=3, pady=(2,10))

        # Label to display selected dates
        selected_text = f"Selected Dates: {', '.join(str(day) for day in sorted(self.selected_dates))}" if self.selected_dates else "Selected Dates: None"
        self.selected_label = tk.Label(self.main_frame, text=selected_text, wraplength=350, font=("Arial", 10))
        self.selected_label.grid(row=row + 2, column=0, columnspan=7, pady=(0,2))

        # Equipment selection checkboxes
        checkbox_frame = tk.Frame(self.main_frame)
        checkbox_frame.grid(row=row + 3, column=0, columnspan=7, pady=(0,2))
        tk.Checkbutton(
            checkbox_frame,
            text="ProtoMAX Waterjet",
            variable=self.waterjet_var,
            command=self.select_waterjet,
            font=("Arial", 10)
        ).pack(side=tk.LEFT, padx=10)
        tk.Checkbutton(
            checkbox_frame,
            text="CNC Milling",
            variable=self.cnc_var,
            command=self.select_cnc,
            font=("Arial", 10)
        ).pack(side=tk.LEFT, padx=10)

        # User profile selector dropdown
        profile_frame = tk.Frame(self.main_frame)
        profile_frame.grid(row=row + 4, column=0, columnspan=7, pady=(6, 2))
        tk.Label(profile_frame, text="User Profile:", font=("Arial", 10)).pack(side=tk.LEFT, padx=(0, 6))
        profile_names = list(self.user_profiles.keys())
        busy = self.refreshing_data or self.registering
        profile_combo = ttk.Combobox(
            profile_frame,
            textvariable=self.selected_profile_var,
            values=profile_names if profile_names else ["No profile found"],
            state=tk.DISABLED if (busy or not profile_names) else "readonly",
            width=22
        )
        if not profile_names:
            self.selected_profile_var.set("No profile found")
        profile_combo.pack(side=tk.LEFT)

        # Headless option checkbox
        tk.Checkbutton(
            self.main_frame,
            text="Headless Mode",
            # state=tk.DISABLED,  # Disabled checkbox
            variable=self.headless_var,
            command=self.toggle_headless_option,
            font=("Arial", 10)
        ).grid(row=row + 5, column=0, columnspan=7, pady=(8,0))

        # Register button
        register_button = ttk.Button(
            self.main_frame,
            text="Register",
            style="Bold.TButton",
            command=self.register,
            state=tk.DISABLED if busy else tk.NORMAL
        )
        register_button.grid(row=row + 6, column=0, columnspan=7, pady=(0,10))

        refresh_button = ttk.Button(
            self.main_frame,
            text="Refresh",
            style="Rounded.TButton",
            command=self.refresh_data,
            state=tk.DISABLED if busy else tk.NORMAL
        )
        refresh_button.grid(row=row + 7, column=0, columnspan=7, pady=0)
        if self.registering:
            status_text = "Booking in progress..."
            status_fg = "blue"
        elif self.refreshing_data:
            status_text = "Refreshing data..."
            status_fg = "green"
        else:
            status_text = f"Last refreshed at: {self.last_refreshed_time}"
            status_fg = "green"
        refreshing_label = tk.Label(self.main_frame, fg=status_fg, text=status_text, font=("Arial", 8))
        refreshing_label.grid(row=row + 8, column=0, columnspan=7, pady=(20,0))

    def select_waterjet(self):
        # Ensure only one checkbox is selected
        if self.waterjet_var.get():
            self.cnc_var.set(0)
            self.selected_dates.clear()
        else:
            self.waterjet_var.set(1)  # Re-select if deselected, to maintain state
            return # Do nothing if waterjet is deselected
        self.availability_data = self.load_availability_data()
        self.update_calendar()


    def select_cnc(self):
        # Ensure only one checkbox is selected
        if self.cnc_var.get():
            self.waterjet_var.set(0)
            self.selected_dates.clear()
        else:
            self.cnc_var.set(1)
            return # Do nothing if CNC is deselected
        self.availability_data = self.load_availability_data()
        self.update_calendar()

    def toggle_headless_option(self):
        is_headless = self.headless_var.get()
        self.non_headless = not is_headless
        self.registor.update_headless(self.non_headless)
        logging.info(f"Headless mode set to: {'ON' if is_headless else 'OFF'}")

    def on_enter(self, day):
        # Change to blue on hover (only for buttons)
        if isinstance(self.buttons[day], ttk.Button):
            self.buttons[day].state(['active'])

    def on_leave(self, day):
        # Revert to original style (only for buttons)
        if isinstance(self.buttons[day], ttk.Button):
            self.buttons[day].state(['!active'])

    def toggle_date(self, day):
        # Toggle selection for available dates only
        if day in self.selected_dates:
            self.selected_dates.remove(day)
            self.buttons[day].config(style="Rounded.TButton")
        else:
            self.selected_dates.append(day)
            self.buttons[day].config(style="Selected.TButton")
        # Sort dates for consistent display
        self.selected_dates.sort()
        # Update selected dates label
        self.update_selected_label()

    def update_selected_label(self):
        selected_text = f"Selected Dates: {', '.join(str(day) for day in sorted(self.selected_dates))}" if self.selected_dates else "Selected Dates: None"
        if self.selected_label is not None:
            self.selected_label.config(text=selected_text)

    def next_month(self):
        if self.month_index < len(self.months) - 1:
            self.month_index += 1
            self.year, self.month = self.months[self.month_index]
            self.selected_dates.clear()
            self.update_calendar()

    def previous_month(self):
        if self.month_index > 0:
            self.month_index -= 1
            self.year, self.month = self.months[self.month_index]
            self.selected_dates.clear()
            self.update_calendar()

    def refresh_data(self):
        if self.refreshing_data or self.registering:
            logging.info("Another operation is already in progress.")
            return
        self.refreshing_data = True
        logging.info("refreshing_data: %s", self.refreshing_data)
        self.update_calendar()
        Thread(target=self._refresh_worker, daemon=True).start()

    def _refresh_worker(self):
        try:
            data = self.extractor.extractMultipleData()
        except Exception as e:
            logging.exception(f"Data refresh failed: {e}")
            data = None
        try:
            self.root.after(0, self._on_refresh_complete, data)
        except tk.TclError:
            pass

    def _on_refresh_complete(self, data):
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        if data is not None:
            self.date_multiple_data = data
            self.availability_data = self.load_availability_data()
            self.last_refreshed_time = str(datetime.datetime.now()).split(".")[0]
        self._reload_profiles()
        self.refreshing_data = False
        self.update_calendar()

    def register(self):
        if self.registering or self.refreshing_data:
            logging.info("Another operation is already in progress.")
            return

        if not self.selected_dates:
            logging.warning("No dates selected for registration.")
            return

        # Check equipment selection
        if self.waterjet_var.get():
            equipment = 0  # ProtoMAX Waterjet
        elif self.cnc_var.get():
            equipment = 1  # CNC Milling
        else:
            logging.warning("Please select an equipment (ProtoMAX Waterjet or CNC Milling).")
            return

        # Load selected user profile
        selected_profile = self.selected_profile_var.get()
        profile_path = self.user_profiles.get(selected_profile)
        if not profile_path:
            logging.warning("No user profile selected. Add a .txt file to the profiles folder or userInfo.txt.")
            return

        user_info = load_user_info(profile_path)
        if user_info is None:
            return

        # Snapshot selected dates and booking parameters before starting background thread
        month = self.month
        dates = [f"{self.year % 100:02d}{month:02d}{day:02d}" for day in self.selected_dates]
        url = self.equipment_dict[equipment][1]
        equipment_name = self.equipment_dict[equipment][0]

        self.selected_dates.clear()
        self.registering = True
        self.update_calendar()
        logging.info(f"Starting registration for {equipment_name} using profile '{selected_profile}'...")
        Thread(target=self._register_worker, args=(user_info, url, dates, month), daemon=True).start()

    def _register_worker(self, user_info, url, dates, month):
        try:
            self.registor.register_multiple_dates(
                lastName=user_info.get("Last Name", ""),
                firstName=user_info.get("First Name", ""),
                phoneNum=user_info.get("Phone Number", ""),
                email=user_info.get("Email", ""),
                content=user_info.get("Content", ""),
                url=url,
                dates=dates,
                month=month,
                projectName=user_info.get("Project", "")
            )
        except Exception as e:
            logging.exception(f"Registration failed: {e}")
        finally:
            try:
                self.root.after(0, self._on_register_complete)
            except tk.TclError:
                pass

    def _on_register_complete(self):
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        self.registering = False
        self.update_calendar()

def main(args):
    app = CalendarApp(args)

    # # Initial calendar setup
    # app.update_calendar()

    # # Start the Tkinter main loop
    # app.root.iconbitmap("autoReg_icon.ico")
    # app.root.mainloop()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auto Booking Calendar Application")
    parser.add_argument('-d', '--debug', action='store_true', help='Run the application in debug mode')
    parser.add_argument( '-n', '--non_headless', action='store_true', help='Run the application in headless mode')

    main(parser.parse_args())