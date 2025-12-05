<?php
/** @var User $user */
$page = 'prepare';
include_once __DIR__ . '/../_header.php';
global $rootURL;
?>




    <!-- Header: Title + Buttons -->
    <div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-2 mb-3 border-bottom">
        <h1 class="h4">
            Prepare (Hover over options to learn more)
        </h1>

        <div class="btn-toolbar mb-2 mb-md-0">
            <button id="add-testset-btn" type="button" class="btn btn-success me-2" hidden data-bs-toggle="modal" data-bs-target="#testsetModal">
                <i class="fas fa-plus"></i> Add Separate Testset
            </button>
            <button id="reset-parameters" onclick="resetMLOpts()" type="button" class="btn btn-secondary me-2">Reset to Defaults</button>
            <button id="submit-to-automl" type="button" class="btn btn-primary ms-2 me-2">Submit for Training</button>
        </div>
    </div>

    <div class="option-section">
        <div class="row">
            <div class="col-md-2">
                <div class="option-item" data-bs-toggle="tooltip" data-bs-trigger="hover" data-bs-placement="top" title="Supervised learning is trained on labeled data whereas unsupervised learning is trained on unlabeled data.">
                    <label class="switch">
                        <input type="checkbox" id="supervisedSwitch" onchange="handleUnsToggle(this)" checked>
                        <span class="slider"></span>
                    </label>
                    <span class="label-text">Supervised Learning</span>
                </div>
            </div>

            <div class="col-md-3">
                <div class="option-item" id="autoSwitchWrapper" data-bs-toggle="tooltip" data-bs-trigger="hover" data-bs-placement="top" title="Auto-determine the optimal number of clusters using unsupervised learning.">
                    <label class="switch">
                        <input type="checkbox" id="autoSwitch" onchange='handleAutodetermineToggle(this)' disabled>
                        <span class="slider"></span>
                    </label>
                    <span class="label-text">Auto-determine number of clusters</span>
                </div>
            </div>
        </div>

    </div>


    <hr style="margin-top: -.3rem;">


    <div class="row">
        <div class="col-md-12">
            <form id="optionsForML">
                <div id="ml-opts">

                </div>
            </form>
        </div>
    </div>

    <div class="modal fade" id="testsetModal" tabindex="-1" role="dialog" aria-labelledby="uploadModalLabel" aria-hidden="true">
        <div class="modal-dialog" role="document">
            <div class="modal-content">
                <div class="modal-header">
                    <h5 class="modal-title" id="testsetModalLabel">Upload Testset</h5>

                    <button type="button" class="close" data-bs-dismiss="modal" aria-label="Close">
                        <span aria-hidden="true">&times;</span>
                    </button>
                </div>
                <div class="modal-body" id="testsetModalBody">
                    <p>Ensure that the testset follows the same format as your original dataset. The same column drops and transformations (if any) will be applied here.</p>
                    <div class="col-lg-12 mb-3 form-floating">
                        <div class="custom-file" id="testsetFile">
                            <input type="file" class="form-control custom-file-input" accept=".csv" id="uploadTestsetFile" aria-describedby="fileHelp">
                        </div>
                    </div>
                </div>
                <div class="modal-footer">
                    <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                    <button type="button" class="btn btn-primary" id="submitTestsetBtn">Upload</button>
                </div>
            </div>
        </div>
    </div>
    <div id="cover-spin"></div>

    <script type="text/javascript">
        var testset_uploaded = false;
        var unsstate = 1;
        var autodeterminestate = 0;
        var classColumn = null;
        var oldParameters = null;
        var changed_supervised_on_rerun = false;

        function handleAutodetermineToggle(el) {
            autodeterminestate = el.checked ? 1 : 0;
            autoDetermineSwitch();
        }

        function handleUnsToggle(el) {
            unsstate = el.checked ? 1 : 0;
            $('#autoSwitch').prop({
                checked: false,
                disabled: el.checked
            });
            autodeterminestate = 0;
            autoDetermineSwitch();
            loadOptions();
        }

        function loadOptions() {

            $('#ml-opts').empty();

            $.ajax({
                url: '<?= $rootURL ?>/reports/get-ml-opts',
                type: 'get',
                data: {
                    'unsstate': unsstate
                },
                success: function(resp) {
                    if (resp.success) {
                        parseMLOpts(resp.parameters);
                        attachOptionListeners();

                        if (oldParameters && !changed_supervised_on_rerun) {
                            setOldParameters(oldParameters);
                        }
                        resetDisabledParams();
                        // if autodetermine was saved true, apply it now
                        autoDetermineSwitch();
                    } else {
                        showError(resp.message);
                    }
                },
                error: function() {
                    showError('Error getting parameters.');
                }
            });
        }

        function autoDetermineSwitch() {
            var disabled_vals = autodeterminestate ? ['kmeans', 'spectralclustering'] : ['hdbscan']

            if (!unsstate) { //Not sure if this will always work or not
                $('#train_group').find('option').each(function() {
                    var $this = $(this);
                    var optionValue = $this.val();

                    // Disable options that are not in the 'vals' array
                    if (disabled_vals.indexOf(optionValue) === -1) {
                        $this.prop('selected', true);
                        $this.prop('disabled', false);
                    } else {
                        $this.prop('selected', false);
                        $this.prop('disabled', true);
                    }
                });

                $('#train_group')
                    .trigger('change')
                    .selectpicker('refresh');
            }


        }

        function attachOptionListeners() {
            $('#synthesize_original, #synthesize_new')
                .off('change')
                .on('change', function() {
                    $('#synthesize_model').prop(
                        'disabled',
                        !($('#synthesize_original').is(':checked') ||
                            $('#synthesize_new').is(':checked'))
                    );
                });

            $('#parameter_tune')
                .off('change')
                .on('change', function() {
                    $('.parameter').prop('disabled', !this.checked);
                    $('.selectpicker').selectpicker('refresh');
                });

            $('#separate_testset')
                .off('change')
                .on('change', function() {
                    $('#add-testset-btn').prop('hidden', !this.checked);
                });

            $('#comprehensive_feature_combinations')
                .off('change')
                .on('change', function() {
                    $('#starting_feature_num, #ending_feature_num, #n_features_loop')
                        .prop('disabled', !this.checked);
                });

            $('#shap_feature_explainability')
                .off('change')
                .on('change', function() {
                    $('#shap_sample_size, #shap_diagram_features')
                        .prop('disabled', !this.checked);
                });

        }

        function resetDisabledParams() {
            $('#synthesize_model, #starting_feature_num, #ending_feature_num, #n_features_loop')
                .prop('disabled', true);
        }

        function resetTooltips() {
            var tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'))
            var tooltipList = tooltipTriggerList.filter(function (tooltipTriggerEl) {
                return !tooltipTriggerEl.getAttribute('aria-describedby');
            }).map(function (tooltipTriggerEl) {
                return new bootstrap.Tooltip(tooltipTriggerEl)
            })
        }

        $(function() {
            let report_uuid = '<?= $report_uuid; ?>';
            $.ajax({
                url: '<?= $rootURL ?>/reports/prepare-parameters',
                type: 'get',
                data: {
                    'report_uuid': report_uuid
                },
                success: function(resp) {
                    if (resp.success) {
                        let initial_task_id = resp.task_id;
                        if ('class_column' in resp) {
                            classColumn = resp.class_column;
                        }
                        if (initial_task_id) {
                            oldParameters = JSON.parse(resp.parameters);
                            if ('separate_testset' in oldParameters && classColumn == null) { //Previous job was supervised, new one is not
                                $('#supervisedSwitch').prop('checked', false);
                                $('#autoSwitch').prop({ checked: false, disabled: false });
                                changed_supervised_on_rerun = true;
                                handleUnsToggle(document.getElementById('supervisedSwitch'));
                                $('#supervisedSwitch').prop('disabled', true);
                            }
                            else {
                                if (!('supervised' in oldParameters)) { //Pre v2 file
                                    oldParameters['supervised'] = 'True';
                                    oldParameters['autodetermineclusters'] = 'False';
                                }
                                $('#supervisedSwitch').prop('checked', oldParameters.supervised == 'True');

                                if (classColumn == null) {
                                    $('#supervisedSwitch').prop('disabled', true);
                                }
                                autodeterminestate = oldParameters.autodetermineclusters == 'True' ? 1 : 0;
                                handleUnsToggle(document.getElementById('supervisedSwitch'));
                                $('#autoSwitch').prop({
                                    checked: oldParameters.autodetermineclusters == 'True',
                                    disabled: $('#supervisedSwitch').is(':checked')
                                });
                                handleAutodetermineToggle(document.getElementById('autoSwitch'));
                            }
                        } else {
                            if (classColumn !== null) {
                                $('#supervisedSwitch').prop('checked', true);
                                $('#autoSwitch').prop({ checked: false, disabled: true });
                                loadOptions(null);
                            }
                            else {
                                $('#supervisedSwitch').prop('checked', false);
                                $('#autoSwitch').prop({ checked: false, disabled: false });
                                handleUnsToggle(document.getElementById('supervisedSwitch'));
                                $('#supervisedSwitch').prop('disabled', true);
                            }
                        }
                    } else {
                        showError(resp.message);
                    }
                },
                error: function() {
                    showError('Error getting task ID.');
                }
            });


        });

        function setOldParameters(parameter_object) {
            for (let key in parameter_object) {
                if (key == 'train_group') {
                    let train_group = parameter_object[key].replace(/'/g, '"');
                    train_group = JSON.parse(train_group);
                    $('#'+key).val(train_group);
                }
                else if (parameter_object[key] == 'True') {
                    $('#'+key).prop('checked', true).trigger('change');
                }
                else if (parameter_object[key] == 'False'){
                    $('#'+key).prop('checked', false).trigger('change');
                }
                else {
                    $('#'+key).val(parameter_object[key]);
                }
            }
            $('select').selectpicker('refresh');
            change_blocked()
            $('#parameter_tune').trigger('change');
        }

        function change_blocked() {
            let models = $('.selectpicker').val();
            let ignore = ['synthesize_model', 'starting_feature_num', 'ending_feature_num', 'n_features_loop']
            $('.toggle-parameter').each(function() {
                let hasClass = 0;
                models.forEach((model) => {
                    if ($(this).hasClass(model)) {
                        hasClass = 1;
                    }
                });
                if (!ignore.includes($(this).attr('id'))) {

                    if (hasClass == 0) {
                        $(this).attr('disabled', 'disabled');
                    }
                    else {
                        $(this).removeAttr('disabled');
                    }
                }

            });
        }

        $("body").on('change optionsChanged','#train_group',function() {
            change_blocked()
            $('#parameter_tune').trigger('change');
        });

        function toggleLoadingScreenOverlay() {
            if ($('#cover-spin').is(':visible')){
                $('#cover-spin').hide();
            } else {
                $('#cover-spin').show();
            }

        }

        $('#uploadTestsetFile').on('change', function() {
            var fileName = $(this).val().split('\\').pop();
            $('#uploadTestsetFileLabel').html(fileName);
        });

        $('#testsetModal').on('hidden.bs.modal', function () {
            $('#uploadTestsetFile').val('');
            $('#uploadTestsetFileLabel').html('Select file...');
        });


        $('#submitTestsetBtn').click(function(){
            let uploadFile = $('#uploadTestsetFile');
            if (uploadFile.val() === null || uploadFile.val() === '') {
                showError('Please upload a .csv file');
                return;
            }
            var file = uploadFile[0].files[0];
            if (file === undefined) {
                showError('Unknown file error encountered');
                return;
            }
            let report_uuid = '<?= $report_uuid; ?>';
            toggleLoadingScreenOverlay();
            var form_data = new FormData();
            form_data.append('file', file);
            form_data.append('report_uuid', report_uuid)
            // get filename from uploaded file
            $.ajax({
                url: '<?= $rootURL ?>/reports/get-column_changes',
                type: 'get',
                data: {
                    'report_uuid': report_uuid
                },
                success: function(res) {
                    let data_types = res.column_changes;
                    form_data.append('data_types', data_types);
                    form_data.append('retest', false);
                    $.ajax({
                        url: '<?= $rootURL ?>/reports/upload-testset',
                        method: 'post',
                        dataType: 'json',
                        data: form_data,
                        processData: false,
                        contentType: false,
                        success: function(res) {
                            toggleLoadingScreenOverlay();
                            if (res.success) {
                                $.ajax({
                                    url: '<?= $rootURL ?>/actions/update_action',
                                    method: 'POST',
                                    data: {
                                        'report_uuid': report_uuid,
                                        'action': 'Uploaded separate testset'
                                    },
                                    success: function(resp) {
                                        showSuccess('Test set uploaded');
                                        testset_uploaded = true;
                                        $('#testsetModal').modal('hide');
                                    },
                                    error: function(xhr, ajaxOptions, thrownError) {
                                        showError('Error communicating with the server');
                                    }
                                });
                            } else {
                                showError(res.message);
                            }
                        },
                        error: function(xhr, ajaxOptions, thrownError) {
                            toggleLoadingScreenOverlay();
                            showError('Error communicating with the server');
                        }
                    });
                },
                error: function(xhr, ajaxOptions, thrownError) {
                    showError('Error communicating with the server');
                }
            });
        }); // upload testset


        function getTrainedModels(name, array) {
            return array
                .filter(pair => pair.name === name)  // Filter pairs with the given name
                .map(pair => pair.value);            // Extract only the values
        }

        $('#submit-to-automl').click(function() {
            if(confirm("Are you sure you want to submit this data for processing?")){
                let form = $('#optionsForML').serializeArray();
                $('.form-check-input').each(function(index, element) {
                    if (!$(element).is(':checked')) {
                        form.push({
                            'name': $(element).attr('name'),
                            'value': "False"
                        });
                    }
                });

                let supervised = false;
                if (document.getElementById('supervisedSwitch').checked) {
                    supervised = true;
                    form.push({'name':'supervised', 'value':'True'})
                } else {
                    form.push({'name':'supervised', 'value':'False'})
                }

                if (document.getElementById('autoSwitch').checked) {
                    form.push({'name':'autodetermineclusters', 'value':'True'})
                } else {
                    form.push({'name':'autodetermineclusters', 'value':'False'})
                }
                if (classColumn !== null) {
                    form.push({'name':'class_column', 'value':classColumn})
                }



                if (!form.some(item => item.name === "train_group")) {
                    showError("Must select at least one model to train");
                    return;
                }

                if (supervised) {
                    let separate_testset = form.find(item => item.name === 'separate_testset');
                    if (separate_testset['value'] === 'True' && testset_uploaded === false) {
                        showError("Please upload a testset or deselect the 'separate testset' option.");
                        return;
                    }
                }

                let report_uuid = '<?= $report_uuid; ?>';
                form.push({'name':'report_uuid', 'value':report_uuid});


                showSuccess("Starting training job. This will take some time, feel free to navigate away from this page.");
                $.ajax({
                    url: '<?= $rootURL ?>/reports/start-training-job',
                    method: 'post',
                    data: {
                        'options':form,
                        'report_uuid':report_uuid,
                    },
                    success: function(data) {
                        if (data.success) {
                            let trained_models_array = getTrainedModels('train_group', form);
                            //let trained_models = trained_models_array.join(', ')
                            let trained_models = JSON.stringify({models: trained_models_array})
                            $.ajax({
                                url: '<?= $rootURL ?>/actions/update_action',
                                method: 'POST',
                                data: {
                                    'report_uuid': report_uuid,
                                    'action': 'Submitted training job',
                                    'addl_info': trained_models
                                },
                                success: function(res) {
                                    if (res.success) {
                                        window.location.href = "<?= $rootURL ?>/result";
                                    }
                                },
                                error: function(xhr, ajaxOptions, thrownError) {
                                    showError('Error communicating with the server');
                                }
                            });
                        } else {
                            showError(data.message);
                        }

                    },
                    error : function(request,error) {
                        console.error("Request: "+JSON.stringify(request));
                    }
                });
            }
        });


        function resetMLOpts(){
            $.ajax({
                url: '<?= $rootURL ?>/reports/get-ml-opts',
                type: 'get',
                data: {
                    'unsstate': unsstate
                },
                success: function(resp) {
                    if (resp.success) {
                        let data = resp.parameters;
                        if (unsstate == 1) {
                            for(let key in data){
                                if (data[key]['default'] == true || data[key]['default'] == false) {
                                    $('#'+key).prop('checked', data[key]['default']).trigger('change');
                                }
                                else {
                                    $('#'+key).val(data[key]['default']);
                                }
                            }
                        } else {
                            $('#autoSwitch').prop({
                                checked: false,
                                disabled: false
                            });
                            autodeterminestate = 0;
                            autoDetermineSwitch();
                            for(let key in data){
                                if (data[key]['default'] == true || data[key]['default'] == false) {
                                    $('#'+key).prop('checked', data[key]['default']).trigger('change');
                                }
                                else {
                                    if (key === 'train_group') {
                                        $('#train_group').find('option:not(:disabled)').prop('selected', true);
                                    }
                                    else {
                                        $('#'+key).val(data[key]['default']);
                                    }

                                }
                            }

                        }
                        change_blocked()
                        $('select').selectpicker('refresh');
                    } else {
                        showError(resp.message);
                    }
                },
                error: function() {
                    showError('Error getting parameters.');
                }
            });
        }

        function parseMLOpts(data){
            let modelparametersalreadydone = 0
            let toAppendNumber = "";
            let toAppendList = "";
            let toAppendBool = "";
            let toggle = 0;
            let first = 1;
            let toggle_checkbox = 0;
            for(let key in data){
                let classes = data[key]['models'].join(' ');
                let display_name = key.split('_').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');

                let tooltipHTML = `<span data-bs-toggle='tooltip' data-bs-placement='top' title='${data[key]['help']}'>${display_name}
                           </span>`
                if (data[key]['type'] == 'int' || data[key]['type'] == 'float' || data[key]['type'] == 'str' || (data[key]['type'] == "list" && key!=='train_group')){
                    if (first == 1) {
                        toAppendNumber += '<h5 class="border-top-param">General Parameters</h5>';
                        first = 0;
                    }
                    if ((key=='n_estimators_start' || key == 'nearest_neighbors_start') && modelparametersalreadydone == 0) {
                        modelparametersalreadydone = 1

                        toAppendNumber += '</div><h5 class="border-top-param">Model Parameters</h5>';
                        toggle = 0;
                    }
                    if (toggle == 0) {
                        if (key=='synthesize_model') {
                            toAppendNumber += '<div class="row border-bottom-param">';
                        } else {
                            toAppendNumber += '<div class="row">';
                        }
                    }
                    if (data[key]['type'] == 'list') {
                        toAppendNumber += `<div class="col-md-6"><div class="input-group mb-3">
                                    <div class="input-group-prepend">
                                        <span class="input-group-text">${tooltipHTML}</span>
                                    </div>
                                    <select name="${key}" id="${key}" class="ms-1 selectpicker toggle-parameter ${classes}" data-actions-box="true">`;
                        for (let i = 0; i < data[key]['default'].length; i++) {
                            toAppendNumber += `<option value="${data[key]['default'][i]}">${data[key]['default'][i]}</option>`;
                        }
                        toAppendNumber += `</select></div></div>`;
                    }
                    else {
                        toAppendNumber += `<div class="col-md-6">
                                        <div class="input-group mb-3">
                                            <div class="input-group-prepend">
                                                <span class="input-group-text"">${tooltipHTML}</span>
                                            </div>
                                            <input type="text" class="form-control toggle-parameter ${classes}" id="${key}" name="${key}" value="${data[key]['default']}" aria-describedby="${data[key]['help']}">
                                        </div>
                                    </div>`;
                    }

                    if (toggle == 0) {
                        toggle = 1;
                    } else{
                        toAppendNumber += '</div>';
                        toggle = 0;
                    }

                } else if (data[key]['type'] == "list"){ //This is train_group only
                    toAppendList += `<div class="input-group mb-3">
                                <div class="input-group-prepend">
                                    <span class="input-group-text"">${tooltipHTML}</span>
                                </div>
                                <select name="${key}" id="${key}" class="ms-1 selectpicker ${classes}" multiple data-actions-box="true">`;
                    for (let i = 0; i < data[key]['default'].length; i++) {
                        toAppendList += `<option value="${data[key]['default'][i]}">${data[key]['default'][i]}</option>`;
                    }
                    toAppendList += `</select></div>`;

                } else if (data[key]['type'] == 'bool'){
                    if (toggle_checkbox == 0) {
                        toAppendBool += '<div class="row">';
                    }
                    if (data[key]['default']) {
                        toAppendBool += `<div class="col-md-6">
                                        <div class="form-check">
                                            <label class="form-check-label mb-3">
                                                <input id="${key}" name="${key}" type="checkbox" class="form-check-input ${classes}" value="True" checked>${tooltipHTML}
                                            </label>
                                        </div>
                                    </div>`;
                    } else {
                        toAppendBool += `<div class="col-md-6">
                                        <div class="form-check">
                                            <label class="form-check-label mb-3">
                                                <input id="${key}" name="${key}" type="checkbox" class="form-check-input ${classes}" value="True">${tooltipHTML}
                                            </label>
                                        </div>
                                    </div>`;
                    }
                    if (toggle_checkbox == 0) {
                        toggle_checkbox = 1;
                    } else{
                        toAppendBool += '</div>';
                        toggle_checkbox = 0;
                    }
                }
            }
            $('#ml-opts').append(toAppendBool);
            $('#ml-opts').append(toAppendList);
            $('#ml-opts').append(toAppendNumber);

            $('select').selectpicker('refresh');
            $('select').selectpicker('selectAll');
            resetTooltips()
        }

    </script>
<?php
include_once __DIR__ . '/../_footer.php';