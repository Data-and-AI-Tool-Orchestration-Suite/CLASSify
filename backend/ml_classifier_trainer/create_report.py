from datetime import date
from dateutil.relativedelta import relativedelta
import os
import configparser
import requests
import json
import pandas as pd
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch
from reportlab.lib.pagesizes import letter
import numpy as np

config = configparser.ConfigParser()
script_dir = os.path.dirname(os.path.abspath(__file__))
config_filepath = os.path.join(script_dir, 'config.ini')
config.read(config_filepath)
api_key = config.get('API Server', 'dataai_api_key')
#root_url = 'http://localhost:8082/classify'
root_url = 'https://classify.ai.uky.edu'
headers = {'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'}

def getNewUsers(starting_date):
    response = requests.get(root_url + '/users/get-by-timestamp', params={'starting_date': starting_date}, headers=headers)

    if response.status_code == 200:
        response_json = json.loads(response.text)
        users = response_json['users']
        if len(users) > 0:
            users_df = pd.DataFrame(users)
            users_df = users_df[['id', 'fullname', 'eppn', 'addedTimestamp', 'idpname']]
        else:
            users_df = pd.DataFrame(columns=['id', 'fullname', 'eppn', 'addedTimestamp', 'idpname'])
    else:
        if response.status_code == 403:
            print('Unauthorized to retrieve report')
            exit()
        print('Query to get new users unsuccessful')
        users_df = pd.DataFrame(columns=['id', 'fullname', 'eppn', 'addedTimestamp', 'idpname'])
    return users_df

def getNewActions(starting_date):
    response = requests.get(root_url + '/actions/get_recent_actions', params={'starting_date': starting_date}, headers=headers)
    response_json = json.loads(response.text)
    if 'success' in response_json and response_json['success']:
        actions = response_json['actions']
        if len(actions) > 0:
            actions_df = pd.DataFrame(actions)
        else:
            actions_df = pd.DataFrame(columns=['uuid', 'user_uuid', 'time_performed', 'report_uuid', 'action', 'addl_info'])
    else:
        if 'error' in response_json and response_json['error'] == 'Unauthorized':
            print('Unauthorized to retrieve report')
            exit()
        print('Query to get new actions unsuccessful')
        actions_df = pd.DataFrame(columns=['uuid', 'user_uuid', 'time_performed', 'report_uuid', 'action', 'addl_info'])
    return actions_df


if __name__ == '__main__':

    starting_date = '06/01/2025'
    reports_directory = 'reports'
    current_date = date.today()
    filename = f'classify_report_{current_date.strftime('%m%d%Y')}.pdf'
    if starting_date == '':
        starting_date = (current_date - relativedelta(months=2)).strftime('%m/%d/%Y')
    users_df = getNewUsers(starting_date)
    actions_df = getNewActions(starting_date)

    user_bullets = []
    if len(users_df) == 1:
        user_bullets.append(f'{len(users_df):,} new user added to self-service tool.')
    else:
        user_bullets.append(f'{len(users_df):,} new users added to self-service tool.')
    if len(users_df) > 0:
        if len(users_df['idpname'].unique()) == 1:
            user_bullets.append(f'New user(s) added from {len(users_df['idpname'].unique())} institution: {users_df['idpname'].unique()[0]}.')
        else:
            user_bullets.append([f'New users added from {len(users_df['idpname'].unique()):,} different institutions:', users_df['idpname'].unique().tolist()])

    uploaded_datasets = actions_df[actions_df['action'] == 'Uploaded dataset']
    submitted_jobs = actions_df[actions_df['action'] == 'Submitted training job']
    new_user_ids = users_df['id'].unique().tolist()
    action_bullets = []
    if len(uploaded_datasets) == 1:
        action_bullets.append(f'{len(uploaded_datasets):,} new dataset uploaded.')
    elif len(uploaded_datasets) == 0:
        action_bullets.append(f'{len(uploaded_datasets):,} new datasets uploaded.')
    else:
        action_bullets.append(f'{len(uploaded_datasets):,} new datasets uploaded across {len(uploaded_datasets['user_uuid'].unique()):,} different user(s).')
    if len(new_user_ids) > 0:
        uploaded_datasets_new_users = uploaded_datasets[uploaded_datasets['user_uuid'].isin(new_user_ids)]
        if len(uploaded_datasets_new_users) > 0:
            last_message = action_bullets.pop()
            action_bullets.append([last_message, [f'{len(uploaded_datasets_new_users):,} new dataset(s) uploaded by {len(uploaded_datasets_new_users['user_uuid'].unique()):,} new user(s).']])
    if len(submitted_jobs) == 0:
        action_bullets.append(f'{len(submitted_jobs):,} new training jobs submitted.')
    else:
        if len(submitted_jobs) == 1:
            action_bullets.append(f'{len(submitted_jobs):,} new training job submitted.')
        else:
            action_bullets.append(f'{len(submitted_jobs):,} new training jobs submitted across {len(submitted_jobs['user_uuid'].unique()):,} different user(s).')
        if len(new_user_ids) > 0:
            submitted_jobs_new_users = submitted_jobs[submitted_jobs['user_uuid'].isin(new_user_ids)]
            if len(submitted_jobs_new_users) > 0:
                last_message = action_bullets.pop()
                action_bullets.append([last_message, [f'{len(submitted_jobs_new_users):,} new training job(s) submitted by {len(submitted_jobs_new_users['user_uuid'].unique()):,} new user(s).']])
        submitted_jobs[['models', 'time']] = submitted_jobs['addl_info'].apply(lambda x: pd.read_json(x, typ='series') if pd.notna(x) else np.nan)
        if not pd.api.types.is_float_dtype(submitted_jobs['time'].dtype): #Sometimes the models and time column get flipped when reading from JSON
            submitted_jobs = submitted_jobs.rename(columns={'time':'models', 'models':'time'})
        total_time = submitted_jobs['time'].sum()
        all_models = submitted_jobs['models'].explode()
        all_models_counts = all_models.value_counts()
        total_model_count = all_models_counts.sum()

        total_seconds_int = int(total_time)
        minutes, seconds = divmod(total_seconds_int, 60)
        hours, minutes = divmod(minutes, 60)

        if hours == 0 and minutes == 0:
            action_bullets.append(f'{seconds} seconds of total training time performed.')
        elif hours == 0:
            action_bullets.append(f'{minutes} minutes and {seconds} seconds of total training time performed.')
        else:
            action_bullets.append(f'{hours:,} hours, {minutes} minutes, and {seconds} seconds of total training time performed.')

        if total_model_count > 0:
            model_strings = []
            for model, count in list(all_models_counts.items()):
                model_strings.append(f'{count:,} {model} models trained.')
            action_bullets.append([f'{total_model_count:,} total models trained.', model_strings])

    content_items = [{'type': 'subheading', 'data': 'New User Data'},
                     {'type': 'bullets', 'data': user_bullets},
                     {'type': 'subheading', 'data': 'New Training Job Data'},
                     {'type': 'bullets', 'data': action_bullets}]


    c = canvas.Canvas(os.path.join(reports_directory, filename), pagesize=letter)
    width, height = letter
    c.setFont('Helvetica-Bold', 16)
    c.drawString(1 * inch, height - 1 * inch, f'CLASSify Report- {current_date.strftime('%m/%d/%Y')}')
    c.line(1 * inch, height - 1.1 * inch, width - 1 * inch, height - 1.1 * inch)
    c.setFont('Helvetica', 12)
    c.drawString(1 * inch, height - 1.3 * inch, f'Report generated for CLASSify self-service tool using data since {starting_date}.')

    y_position = height - 1.5 * inch
    line_spacing = 0.3 * inch
    subheading_spacing = 0.4 * inch


    def check_page_break(current_y, needed_space):
        """Checks if a page break is needed and creates one if so."""
        if current_y < needed_space:
            c.showPage()
            c.setFont('Helvetica', 12)  # Reset font on new page
            return height - 1 * inch  # Return new y_position
        return current_y


    for item in content_items:
        item_type = item.get('type')
        item_data = item.get('data')

        if item_type == 'subheading':
            # Add space before the subheading
            y_position -= subheading_spacing
            y_position = check_page_break(y_position, 1.5 * inch)

            c.setFont('Helvetica-Bold', 12)
            c.drawString(1.1 * inch, y_position, item_data)
            c.setFont('Helvetica', 12)  # Switch back to regular font
            y_position -= line_spacing  # Add a little space after the subheading

        elif item_type == 'bullets':
            for bullet_item in item_data:
                y_position = check_page_break(y_position, 1 * inch)

                if isinstance(bullet_item, str):
                    # This is a simple, top-level bullet point
                    bullet_text = f"• {bullet_item}"
                    c.drawString(1.2 * inch, y_position, bullet_text)
                    y_position -= line_spacing

                elif isinstance(bullet_item, (list, tuple)) and len(bullet_item) == 2:
                    # This is a main bullet with a list of sub-bullets
                    main_bullet_text = f"• {bullet_item[0]}"
                    sub_bullets = bullet_item[1]

                    c.drawString(1.2 * inch, y_position, main_bullet_text)
                    y_position -= line_spacing

                    # Now, draw the sub-bullets
                    for sub_point in sub_bullets:
                        y_position = check_page_break(y_position, 1 * inch)
                        # Use a different bullet character and indent further
                        sub_bullet_text = f"  - {sub_point}"
                        c.drawString(1.4 * inch, y_position, sub_bullet_text)
                        y_position -= line_spacing


    c.save()
    users_df = users_df.sort_values(by='addedTimestamp')
    actions_df = actions_df.drop(['uuid'], axis=1).sort_values(by='time_performed')
    with pd.ExcelWriter(os.path.join(reports_directory, filename[:-4]+'.xlsx'), engine='xlsxwriter') as writer: #Save results to excel file
        users_df.to_excel(writer, sheet_name="New User Data", index=False)
        actions_df.to_excel(writer, sheet_name="New Training Job Data", index=False)

