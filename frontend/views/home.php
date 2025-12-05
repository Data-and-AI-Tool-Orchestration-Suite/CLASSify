<?php
/** @var User $user */
$page = 'home';
include_once __DIR__ . '/_header.php';
global $rootURL;
?>
    <!-- Include jQuery from a CDN -->
    <script src="https://code.jquery.com/jquery-3.6.0.min.js"></script>

    <div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-2 mb-3 border-bottom">
        <h1 class="h4">Data - <span class="text-muted">Upload</span></h1>
    </div>

    <div class="row selection-btns">
        <div class="col-md-6">
            <a id="add-data-btn" data-bs-toggle="modal" data-bs-target="#uploadModal">
                <div class="center-home-sects">
                    <span><i class="fa fa-plus"></i></span><br>
                    <h5>Add Data File</h5>
                </div>
            </a>
        </div>
        <div class="col-md-6">
            <a id="view-all-btn" href="<?= $rootURL?>/result" class="center-home-sects">
                <div class="center-home-sects">
                    <span><i class="fas fa-bars"></i></span><br>
                    <h5>View All Data</h5>
                </div>
            </a>
        </div>
    </div>

    <div class="row">
        <div class="col">
            
            <h2 id="preview-text" style="display:none;">Preview</h2>
            <table id="collection" class="table table-bordered dt-responsive responsive-text" style="width:100%">
                <thead>
                    <tr></tr>
                </thead>
                <tbody>
                </tbody>
                <tfoot>
                    <tr></tr>
                </tfoot>
            </table>
        </div>
    </div>

    <!-- choose features modal -->
    <div class="modal fade" id="columnsModal" tabindex="-1" role="dialog" aria-labelledby="columnsModalLabel" aria-hidden="true">
        <div class="modal-dialog" role="document">
            <div class="modal-content">
                <div class="modal-header">
                    <h5 class="modal-title" id="columnsModalLabel">Preview&nbsp;</h5>
                    <div class="spinner-border" role="status" id="spinner" style="display:none;">
                      <span class="sr-only">Loading...</span>
                    </div>
                    <button type="button" class="close" data-bs-dismiss="modal" aria-label="Close">
                        <span aria-hidden="true">&times;</span>
                    </button>
                </div>
                <div class="modal-body" id="columnsModalBody">
                    <h5>Choose which columns to include in uploaded dataset.</h5>
                    <h6>You may also change data types of each column here.</h6>
                    <h6>Categorical variables will be one-hot encoded.</h6>
                    <div class="row">
                        <div class="col-md-12">
                            <h6><b>Choose which column represents your class labels:</b></h6>
                            <select id="select-class" class="selectpicker ms-2 me-1 mb-1" title="Choose classifier column" data-width="100%" data-live-search="true">
                                <option value="no-class-column-selected" style="color:gray; font-style: italic;">No Class Column</option>
                            </select>
                        </div>
                    </div>
                    <div class="row">
                        <div class="col-md-12">
                            <form id="columns">
                                <div id="column_names" class="columns-div">

                                </div>
                            </form>
                        </div>
                    </div>
                </div>
                <div class="modal-footer">
                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                    <button type="button" class="btn btn-primary" id="submit-to-automl" onclick="submitToAutoML()">Upload Dataset</button>
                    <a href="<?= $rootURL ?>/result" id="gotoMLOpts" type="button" class="btn btn-primary me-2" style="display:none;">
                        <i class="fa fa-eye"></i> View Uploaded Data
                    </a>
                </div>
            </div>
        </div>
    </div>

    <!-- upload file Modal -->
    <div class="modal fade" id="uploadModal" tabindex="-1" role="dialog" aria-labelledby="uploadModalLabel" aria-hidden="true">
        <div class="modal-dialog" role="document">
            <div class="modal-content">
                <div class="modal-header" style="flex-wrap: wrap;">
                    <h5 class="modal-title" id="uploadModalLabel">Upload Report</h5>
<!--                    <div class="fa-solid fa-circle-info help-tooltip">-->
<!--                        <span class="tooltip-text" id="help-tooltip-text">Tooltip text</span>-->
<!--                    </div>-->
                    <a id="site-help" class="fa fa-question-circle me-auto" aria-hidden="true" onmouseover="show_tooltip()" onmouseout="hide_tooltip()"></a>
                    <div id="instruction-panel" class="instruction-panel"> <!-- This div contains the tooltip -->
                        <h5>Tips for Uploading Reports:</h5>
                        <ul>
                            <li>Report must be in the .csv file format</li>
                            <li>You will be able to select a class column on the next page</li>
                            <ul>
                                <li>If your class label is binary, ensure it only has values 0/1, yes/no, or TRUE/FALSE</li>
                                <li>If the class label is multiclass, it must have integer values (0,1,2...)</li>
                            </ul>
                            <li>You will also be able to drop any unnecessary columns on the next page. It is recommended to drop any index or ID columns</li>
                            <li>Rows with missing values can be handled through Classify in several ways</li>
                            <ul>
                                <li>For each column with missing values, you can choose to drop missing rows, synthetically fill, or use a constant fill value</li>
                                <li>Any other method for handling missing data should be done before uploading to Classify</li>
                            </ul>
                            <li>Categorical string variables will be automatically one-hot encoded. Ordinal encodings (encoding categories as integers) should be done before uploading</li>
                            <ul>
                                <li>If you have a column with a high number of unique categories, it is recommended to drop this column or encode differently prior to upload</li>
                            </ul>
                        </ul>
                    </div>
                    <h6>(Not HIPAA-Compliant)</h6>
                </div>
                <div class="modal-body" id="uploadModalBody">
                        <div class="col-lg-12 mb-3 form-floating">
                            <div class="custom-file" id="customFile">
                                <input type="file" class="form-control custom-file-input" accept=".csv" id="uploadReportFile" aria-describedby="fileHelp">
                            </div>
                        </div>
                    </div>
                    <div class="modal-footer">
                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                    <button type="button" class="btn btn-primary" id="submitUploadBtn">Preview</button>
                </div>
            </div>
        </div>
    </div>

    <div class="modal fade" id="mappingModal" tabindex="-1" aria-labelledby="mappingModalLabel" aria-hidden="true">
        <div class="modal-dialog">
            <div class="modal-content">
                <div class="modal-header">
                    <h5 class="modal-title" id="mappingModalLabel">Map Class Labels to Integers</h5>
                    <button type="button" class="close" data-dismiss="modal" aria-label="Close">
                        <span aria-hidden="true">&times;</span>
                    </button>
                </div>
                <div class="modal-body">
                    <p class="mapping-modal-text">
                        Drag the names of your classes on the left to map to the numbers on the right (ML models require integer classes). While the specific mapping of integers will not affect the
                        performance of the model, it will affect the interpretation of the results (i.e. precision vs. recall), so choose a mapping intuitive to your use case.
                    </p>
                    <hr>
                    <div class="mapping-container">
                        <div class="column" id="stringColumn">
                            <!-- Draggable string items will be populated here -->
                        </div>
                        <div class="column" id="integerColumn">
                            <!-- Integer slots will be populated here -->
                        </div>
                    </div>
                </div>
                <div class="modal-footer">
                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancel</button>
                    <button type="button" class="btn btn-primary" id="submitMappingBtn" onclick="saveMapping()">Submit Mapping</button>
                    <a href="<?= $rootURL ?>/result" id="gotoMLOptsMapping" type="button" class="btn btn-primary me-2" style="display:none;">
                        <i class="fa fa-eye"></i> View Uploaded Data
                    </a>
                </div>
            </div>
        </div>
    </div>

    <div id="cover-spin"></div>
   
    <script type="text/javascript">
        var collection = {};
        var collectionTable = $('#collection');
        var collectionDataTable = null;
        var report_uuid = null;
        var uploaded_to_clearml=false;
        var global_form=null;
        var class_column=null;

        $(function() {

        }); //document ready

        function show_tooltip() {
            var panel = document.getElementById("instruction-panel");
            panel.style.display = "block";
        }

        function hide_tooltip() {
            var panel = document.getElementById("instruction-panel");
            panel.style.display = "";
        }

        $('#uploadReportFile').on('change', function() {
            var fileName = $(this).val().split('\\').pop();
            $('#uploadReportFileLabel').html(fileName);
        });

        $('#uploadModal').on('hidden.bs.modal', function () {
            $('#uploadReportFile').val('');
            $('#uploadReportFileLabel').html('Select file...');
        });

        $('#mappingModal').on('hidden.bs.modal', function () {
            if (!uploaded_to_clearml) {
                saveMapping()
            }
        });

        $('#columnsModal').on('hidden.bs.modal', function () {
            document.getElementById('column_names').innerHTML = '';
            $('#select-class').empty();
            $('#select-class').append('<option value="no-class-column-selected" style="color:gray; font-style: italic;">No Class Column</option>');
            $("#select-class").selectpicker('refresh');
            if (!uploaded_to_clearml) {
                $.ajax({
                    url: '<?= $rootURL ?>/actions/update_action',
                    method: 'POST',
                    data: {
                        'report_uuid': report_uuid,
                        'action': 'Deleted report'
                    },
                    success: function(res) {
                        if (res.success) {
                            $.ajax({ //Delete report to prevent clearml dataset error
                                url: '<?= $rootURL ?>/reports/delete',
                                type: 'POST',
                                data: {
                                    'report_uuid': report_uuid
                                },
                                success: function(data) {
                                    if (data.success){
                                    } else {
                                        showError(data.message);
                                    }
                                },
                                error: function (xhr, status, error) {
                                }
                            });
                        } else {
                            showError(res.message);
                        }
                    },
                    error: function(xhr, ajaxOptions, thrownError) {
                        showError('Error communicating with the server');
                    }
                });

            }
            else { //Already uploaded to clearml
                $('#gotoMLOpts').hide();
                $('#submit-to-automl').show();
                uploaded_to_clearml=false;
            }
        });

        $('#submitUploadBtn').click(function(){
            let uploadFile = $('#uploadReportFile');
            if (uploadFile.val() === null || uploadFile.val() === '') {
                showError('Please upload a .csv file');
                return;
            }
            var file = uploadFile[0].files[0];
            if (file.name.includes(' ')) { //If space in file name, remove it
                file = new File(
                    [file], // File content remains the same
                    file.name.replace(/\s+/g, '_'), // Replace spaces with underscores
                    { type: file.type } // Preserve the file type
                );
            }
            if (!file.name.endsWith('.csv')) {
                showError('File must be a .csv');
                return;
            }

            if (file.name.length > 104) { //100 characters + .csv
                showError('File name exceeds maximum length. Reduce name to less than 100 characters');
                return;
            }

            if (file === undefined) {
                showError('Unknown file error encountered');
                return;
            }
            let max_filesize = 500*1024*1024; //500 MB
            if (file.size > max_filesize) {
                showError('File is too large. Max filesize is 500 MB');
                return;
            }

            toggleLoadingScreenOverlay();

            var form_data = new FormData();
            form_data.append('file', file);
            // get filename from uploaded file
            $.ajax({
                url: '<?= $rootURL ?>/reports/submit',
                method: 'post',
                dataType: 'json',
                data: form_data,
                processData: false,
                contentType: false,
                success: function(res) {
                    if (res.success) {
                        let column_types = res.column_types;
                        report_uuid = res.report_uuid;
                        $.ajax({
                            url: '<?= $rootURL ?>/actions/update_action',
                            method: 'POST',
                            data: {
                                'report_uuid': report_uuid,
                                'action': 'Uploaded dataset'
                            },
                            success: function(res) {
                                if (res.success) {
                                    toggleLoadingScreenOverlay();
                                    showSuccess('Dataset uploaded');
                                    $('#uploadModal').modal('hide');
                                    $('#columnsModal').modal('show');
                                    showColumns(column_types['data_types'], column_types['missing_values']);
                                } else {
                                    showError(res.message);
                                    toggleLoadingScreenOverlay();
                                }
                            },
                            error: function(xhr, ajaxOptions, thrownError) {
                                toggleLoadingScreenOverlay();
                                showError('Error communicating with the server');
                            }
                        });

                    } else {
                        showError(res.message);
                        toggleLoadingScreenOverlay();
                    }
                },
                error: function(xhr, ajaxOptions, thrownError) {
                    toggleLoadingScreenOverlay();
                    showError('Error communicating with the server');
                }
            });
            //         }
            //         else {
            //             showError(data.message);
            //             toggleLoadingScreenOverlay();
            //         }
            //     },
            //     error: function (xhr, status, error) {
            //         showError("Error communicating with the server.");
            //         toggleLoadingScreenOverlay();
            //         return null;
            //     }
            // });

        }); // upload

        // --- Function to populate the modal ---
        function populateMappingModal(strings) {
            stringArray = strings;
            $('#integerColumn').empty();
            $('#stringColumn').empty();

            strings.forEach((str, index) => {
                // Create the static integer slot on the left
                const integerSlotHtml = `
                        <div class="integer-slot">
                            <span class="integer-label">${index}</span>
                        </div>
                    `;
                $('#integerColumn').append(integerSlotHtml);

                // Create the draggable string item on the right
                const stringItemHtml = `
                        <div class="string-item" draggable="true" data-string-value="${str}">
                            ${str}
                        </div>
                    `;
                $('#stringColumn').append(stringItemHtml);
            });
            addDragAndDropListeners();
        }

        // --- Drag and Drop Logic ---
        function addDragAndDropListeners() {
            const draggables = document.querySelectorAll('.string-item');
            const container = document.getElementById('stringColumn');

            draggables.forEach(draggable => {
                draggable.addEventListener('dragstart', () => {
                    draggable.classList.add('dragging');
                });

                draggable.addEventListener('dragend', () => {
                    draggable.classList.remove('dragging');
                });
            });

            container.addEventListener('dragover', e => {
                e.preventDefault();
                const afterElement = getDragAfterElement(container, e.clientY);
                const dragging = document.querySelector('.dragging');
                if (afterElement == null) {
                    container.appendChild(dragging);
                } else {
                    container.insertBefore(dragging, afterElement);
                }
            });
        }

        function getDragAfterElement(container, y) {
            const draggableElements = [...container.querySelectorAll('.string-item:not(.dragging)')];

            return draggableElements.reduce((closest, child) => {
                const box = child.getBoundingClientRect();
                const offset = y - box.top - box.height / 2;
                if (offset < 0 && offset > closest.offset) {
                    return { offset: offset, element: child };
                } else {
                    return closest;
                }
            }, { offset: Number.NEGATIVE_INFINITY }).element;
        }

        function show_class_category_modal(class_column) {
            $.ajax({ //Update table with column changes so they can be applied to test set if necessary
                url: '<?= $rootURL ?>/reports/get-class-column-values',
                type: 'GET',
                data: {
                    'report_uuid': report_uuid,
                    'class_column': class_column
                },
                success: function(data) {
                    if (data['success']) {
                        $('#columnsModal').modal('hide');
                        let categories = data['message'];
                        populateMappingModal(categories);
                        uploaded_to_clearml = true;
                        $('#mappingModal').modal('show');
                    } else {
                        showError(data['message'])
                    }
                },
                error: function (xhr, status, error) {
                    showError("Error communicating with the server.");
                }
            });
        }

        function saveMapping() {
            let finalMapping = {};
            let finalStringOrder = [];
            $('#stringColumn').find('.string-item').each(function() {
                finalStringOrder.push($(this).data('string-value'));
            });

            // Create the mapping based on the final order
            finalStringOrder.forEach((str, index) => {
                finalMapping[str] = index;
            });
            $.ajax({ //Set new column in dataframe with mapped values
                url: '<?= $rootURL ?>/reports/set-class-column-mapping',
                type: 'POST',
                data: {
                    'report_uuid': report_uuid,
                    'class_column': class_column,
                    'mapping': finalMapping
                },
                success: function(data) {
                    if (data['success']) {
                        saveColumnChanges(global_form);
                    } else {
                        showError(data['message'])
                    }
                },
                error: function (xhr, status, error) {
                    showError("Error communicating with the server.");
                }
            });

        }


        function showColumns(data_types, missing_values) {
            let toAppendBool = "";
            let toggle = 0;
            let column_names = []
            Object.keys(data_types).forEach((column) => {
                column_name = column.replace(/^\w/, c => c.toUpperCase());
                column_names.push(column)
                toAppendBool += `<div class="form-check" style="border-bottom: 0.1rem solid;`
                if (toggle == 1) {
                    toAppendBool += ' background-color: #DDDDDD;'
                }
                toAppendBool += `">
                                    <input id="${column}" type="checkbox" class="form-check-input" checked>
                                    <label for="${column}" class="bold-label">${column_name}</label>
                                    <div class="row">
                                        <div class="col-md-1">
                                        </div>
                                        <div class="col-md-3">
                                            <label class="form-check-label mb-3" title="integer">
                                                <input id="${column}-integer" name="${column}" type="radio" class="form-check-input"`
                if (data_types[column]=='integer') {
                    toAppendBool += ' checked'
                }
                toAppendBool += `>Integer
                                            </label>
                                        </div>
                                        <div class="col-md-2">
                                            <label class="form-check-label mb-3" title="float">
                                                <input id="${column}-float" name="${column}" type="radio" class="form-check-input"`
                if (data_types[column]=='float') {
                    toAppendBool += ' checked'
                }
                toAppendBool += `>Float
                                            </label>
                                        </div>
                                        <div class="col-md-2">
                                            <label class="form-check-label mb-3" title="bool">
                                                <input id="${column}-bool" name="${column}" type="radio" class="form-check-input"`
                if (data_types[column]=='bool') {
                    toAppendBool += ' checked'
                }
                toAppendBool += `>Bool
                                            </label>
                                        </div>
                                        <div class="col-md-3">
                                            <label class="form-check-label mb-3" title="categorical">
                                                <input id="${column}-categorical" name="${column}" type="radio" class="form-check-input"`
                if (data_types[column]=='string') {
                    toAppendBool += ' checked'
                }
                toAppendBool += `>Categorical
                                            </label>
                                        </div>
                                    </div>`
                if (missing_values[column]) {
                    toAppendBool += `<div class="row"><div class="col-md-5">
                                    <p>Contains missing values.<\p></div><div class="col-md-4">
                                    <select id="${column}-missing-values" name="${column}" class="selectpicker" style="display:block !important;">
                                        <option value="drop">Drop Missing Rows</option>
                                        <option value="constant">Constant Fill Value</option>
                                        <option value="synthetic">Synthetically Fill</option>
                                    </select></div>
                                    <div class="col-md-1"><input type="text" id="${column}-fill-value" name="${column}" value="0" size="6" hidden></div></div>`;
                }
                toAppendBool += `</div>`;
                if (toggle == 0) {
                    toggle = 1;
                }
                else {
                    toggle = 0;
                }
            });
            $('#columnsModal #column_names').append(toAppendBool);
            var modal = document.getElementById('columnsModal');
            var modal_checkboxes = modal.querySelectorAll("input[type='checkbox']")
            var missing_dropdowns = modal.querySelectorAll("select");
            missing_dropdowns = Array.from(missing_dropdowns).filter(function(selectElement) {
                return selectElement.id !== 'select-class';
            });
            let classOptionExists = false;
            column_names.forEach(function(name) {
                var option = $('<option></option>').val(name).text(name.replace(/^\w/, c => c.toUpperCase()));
                $('#select-class').append(option);

                if (name.toLowerCase() === 'class') {
                    option.prop('selected', true);
                    classOptionExists = true;
                }
            });
            if (!classOptionExists) {
                $('#select-class').prop('selectedIndex', -1);
            }
            $("#select-class").selectpicker('refresh');

            modal_checkboxes.forEach(function(checkbox) {
                checkbox.addEventListener('click', function() {
                    if (!this.checked) {
                        var radios = modal.querySelectorAll("input[type='radio'][name='" + this.id + "']");
                        radios.forEach(function(radio) {
                            radio.disabled = true;
                        });
                        var selectpickers = modal.querySelectorAll("select[name='" + this.id + "']");
                        selectpickers.forEach(function(selectpicker) {
                            $(selectpicker).prop('disabled', true);
                        });
                        var texts = modal.querySelectorAll("input[type='text'][name='" + this.id + "']");
                        texts.forEach(function(text) {
                            text.disabled = true;
                        });
                    } else {
                        var radios = modal.querySelectorAll("input[type='radio'][name='" + this.id + "']");
                        radios.forEach(function(radio) {
                            radio.disabled = false;
                        });
                        var selectpickers = modal.querySelectorAll("select[name='" + this.id + "']");
                        selectpickers.forEach(function(selectpicker) {
                            $(selectpicker).prop('disabled', false);
                        });
                        var texts = modal.querySelectorAll("input[type='text'][name='" + this.id + "']");
                        texts.forEach(function(text) {
                            text.disabled = false;
                        });
                    }
                });
            });

            missing_dropdowns.forEach(function(dropdown) {
               dropdown.addEventListener('change', function(event) {
                   let select_id = event.target.id.slice(0, -15);
                   let text_id = select_id + '-fill-value'
                   if (event.target.value === 'constant') {
                       if (document.getElementById(select_id+'-categorical').checked) { //Change default value for categorical variables
                           document.getElementById(text_id).value = 'Unknown';
                       } else {
                           document.getElementById(text_id).value = '0';
                       }
                       document.getElementById(text_id).removeAttribute('hidden');
                   } else {
                       document.getElementById(text_id).setAttribute('hidden', true);
                   }
               });
            });

            $("#select-class").on('changed.bs.select', function (e, clickedIndex, isSelected, previousValue) {
                $('#select-class').closest('.bootstrap-select').removeClass('highlighted');
            });
        }

        function submitToAutoML() {
            if(confirm("Are you sure you want to submit this data for processing?")){
                toggleLoadingScreenOverlay()
                global_form = null;
                let error = 0;
                //let form = $('#column_names').serializeArray();
                let form = [];
                class_column = $('#select-class').val();
                if (class_column == null || class_column === 'no-class-column-selected') {
                    if(!confirm("You have not selected a class column, which will limit your potential models to only unsupervised clustering. Continue?")){
                        $('#select-class').closest('.bootstrap-select').addClass('highlighted'); //Highlight the selectpicker to emphasize to user
                        error = 1;
                    }
                }
                let show_class_categories_modal = false;
                $('.form-check-input').each(function(index, element) {
                    if ($(element).attr('type') === 'checkbox') {
                        if (element.id === class_column) {
                            if (!$(element).is(':checked')) {
                                showError('Your chosen class column, "'+element.id+'", must be selected in the column list.');
                                error = 1;
                                return;
                            }
                        }
                        let checked_type = document.querySelector('input[name="'+element.id+'"]:checked').id;
                        let type = checked_type.substring(checked_type.lastIndexOf('-')+1);
                        if ((element.id === class_column ) && (type === 'float')) {
                            showError('Your chosen class column, "'+element.id+'", cannot be of type float.');
                            error = 1;
                            return;
                        }
                        else if ((element.id === class_column) && (type === 'categorical')) {
                            show_class_categories_modal = true;
                        }
                        if (document.getElementById(element.id+'-missing-values')) { //If there's missing values to deal with
                            let fill_method = document.getElementById(element.id+'-missing-values').value;
                            let fill_value = null;
                            if (fill_method === 'constant') {
                                fill_value = document.getElementById(element.id+'-fill-value').value;
                                if (type === 'integer') {
                                    if (Number.isInteger(Number(fill_value))) {
                                        fill_value = Number(fill_value);
                                    } else {
                                        showError('Fill value for column '+element.id+' not valid for type integer.');
                                        error = 1;
                                        return;
                                    }
                                }
                                else if (type === 'float') {
                                    if (!isNaN(Number(fill_value)) && (Number.isFinite(Number(fill_value)))) {
                                        fill_value = Number(fill_value);
                                    } else {
                                        showError('Fill value for column '+element.id+' not valid for type float.');
                                        error = 1;
                                        return;
                                    }
                                }
                                else if (type === 'bool') {
                                    if (fill_value === 'true' || fill_value === '1' || fill_value === 'True' || fill_value === 'TRUE') {
                                        fill_value = 1;
                                    } else if (fill_value === 'false' || fill_value === '0' || fill_value === 'False' || fill_value === 'FALSE'){
                                        fill_value = 0;
                                    } else {
                                        showError('Fill value for column '+element.id+' not valid for type bool.');
                                        error = 1;
                                        return;
                                    }
                                } //Don't need to check categorical type, because any entry would be valid for string
                            }
                            if (element.id === class_column) {
                                form.push({column:element.id, data_type:type, checked:$(element).is(':checked'), missing:fill_method, fill_value:fill_value, class:true})
                            }
                            else {
                                form.push({column:element.id, data_type:type, checked:$(element).is(':checked'), missing:fill_method, fill_value:fill_value})
                            }
                        }
                        else {
                            if (element.id === class_column) {
                                form.push({column:element.id, data_type:type, checked:$(element).is(':checked'), missing:null, fill_value:null, class:true})
                            }
                            else {
                                form.push({column:element.id, data_type:type, checked:$(element).is(':checked'), missing:null, fill_value:null})
                            }
                        }
                    // } else {
                    //     form.push({column:element.id, data_type:'none', checked:false}) //If dropped column, update actions
                    // }

                    }
                });
                toggleLoadingScreenOverlay();
                if (error === 1) {
                    return null;
                }
                else if (report_uuid !== null) {
                    if (show_class_categories_modal === true) {
                        global_form = form;
                        show_class_category_modal(class_column);
                    } else {
                        saveColumnChanges(form);
                    }


                } else {
                    showError("Please upload a file first.");
                }
            }
        }

        function saveColumnChanges(form) {
            toggleLoadingScreenOverlay();
            $.ajax({ //Update table with column changes so they can be applied to test set if necessary
                url: '<?= $rootURL ?>/reports/set-column_changes',
                type: 'POST',
                data: {
                    'report_uuid': report_uuid,
                    'column_changes': JSON.stringify(form)
                },
                success: function(data) {
                    if (data.success == false) {
                        toggleLoadingScreenOverlay()
                        showError(data.message);
                        return null;
                    }
                    else {
                        showSuccess(data.message);
                        if (global_form === null) {
                            $('#gotoMLOpts').show();
                            $('#submit-to-automl').hide();
                        } else {
                            $('#gotoMLOptsMapping').show();
                            $('#submitMappingBtn').hide();
                        }
                        uploaded_to_clearml=true;
                        toggleLoadingScreenOverlay()
                    }

                },
                error: function (xhr, status, error) {
                    toggleLoadingScreenOverlay()
                    showError("Error communicating with the server.");
                    return null;
                }
            });
        }



        function toggleLoadingScreenOverlay() {
            if ($('#cover-spin').is(':visible')){
                $('#cover-spin').hide();
            } else {
                $('#cover-spin').show();
            }

        }
    </script>
<?php
include_once __DIR__ . '/_footer.php';
