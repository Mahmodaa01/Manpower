# Project Management Feature

## Overview

The Project Management feature has been added to the Manpower Management module, allowing users to track and manage projects with customer information, PO numbers, and analytics.

## Features

### Project Model

- **Project Name**: Unique identifier for each project
- **Customer**: Many-to-one relationship with business partners
- **PO Numbers**: Many-to-many relationship with custom PO number records
- **PO Expiration Date**: Date when PO numbers expire
- **Analytic Account**: Many-to-one relationship with analytic accounts
- **Additional Fields**: Description, start/end dates, and status tracking

### Views

#### Kanban View (Default)

- **Default View**: Projects are displayed in kanban format by default
- **Grouping**: Projects are grouped by status (Draft, Active, Completed, Cancelled)
- **Card Information**: Each card shows project name, customer, PO count, expiration date, and days remaining
- **Open Button**: Right-bottom corner button to open the project form
- **Status Colors**: Visual status indicators with color coding

#### Form View

- **Header**: Status bar showing project progression
- **Main Section**: Project name, customer, analytic account, and dates
- **PO Numbers Tab**: Editable list to add/manage PO numbers with amounts and notes
- **Description Tab**: Rich text area for project details

#### List View

- **Columns**: Project name, customer, PO count, expiration dates, analytic account, status
- **Sorting**: Click column headers to sort
- **Search**: Filter by project name, customer, or analytic account

### PO Number Management

- **Custom PO Numbers**: Manually add PO numbers (not linked to purchase orders)
- **Amount Tracking**: Each PO number can have an associated amount
- **Currency Support**: PO amounts support different currencies
- **Notes**: Additional information for each PO number

### Security

- **User Access**: Basic users can view projects
- **HR Managers**: Full CRUD access to projects
- **Sales Managers**: Full CRUD access to projects

## Usage

### Creating a New Project

1. Navigate to **Manpower Management > Projects**
2. Click **Create** button
3. Fill in required fields:
   - Project Name
   - Customer
   - PO Expiration Date (optional)
   - Analytic Account (optional)
4. Add PO numbers in the PO Numbers tab
5. Set project status and save

### Managing PO Numbers

1. Open a project in form view
2. Go to the **PO Numbers** tab
3. Click **Add a line** to add new PO numbers
4. Enter PO number, amount, currency, and notes
5. Save the project

### Using the Kanban View

1. Projects are automatically grouped by status
2. Drag and drop projects between status columns
3. Click the **Open** button on any card to view/edit the project
4. Use filters to show specific project states

### Status Management

- **Draft**: Initial project state
- **Active**: Project is currently running
- **Completed**: Project has finished
- **Cancelled**: Project was cancelled

## Technical Details

### Models

- `manpower.project`: Main project model
- `project.po.number`: PO number records

### Dependencies

- `analytic`: For analytic account integration
- `hr`: For HR management features
- `account`: For accounting features
- `sale`: For sales features

### Access Rights

- Base users: Read-only access
- HR Managers: Full access
- Sales Managers: Full access

## Customization

### Adding New Fields

To add new fields to projects, modify the `manpower.project` model in `models/project.py`.

### Modifying Views

View definitions are in `views/project_views.xml` and can be customized as needed.

### Security Rules

Access rights are defined in `security/ir.model.access.csv` and can be modified for different user groups.
