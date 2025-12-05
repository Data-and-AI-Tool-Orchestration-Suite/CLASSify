<?php
/** @var UserSession $userSession */
$page = "projects";

include_once __DIR__ . '/../_header.php';
?>
    <div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-2 mb-3 border-bottom">
        <h1 class="h4">Projects</h1>
        <div class="btn-toolbar mb-2 mb-md-0">
            <button type="button" class="btn btn-success"  onclick="showProjectModal()">
                <i class="fas fa-plus mr-1"></i> Create New Project
            </button>
        </div>
    </div>
    <div class="row">
        <div class="col">
            <table id="projects-table" class="table table-striped table-bordered dt-responsive responsive-text" style="width:100%">
                <thead>
                <tr>
                    <th>Name</th>
                    <th>Actions</th>
                </tr>
                </thead>
                <tbody>
                </tbody>
                <!-- <tfoot>
                <tr>
                    <th>ID</th>
                    <th>Name</th>
                    <th>Weights</th>
                    <th>Base Model</th>
                    <th>Actions</th>
                </tr>
                </tfoot> -->
            </table>
        </div>
    </div>


    <div class="modal" id="projectModal" tabindex="-1" role="dialog" aria-labelledby="projectModalLabel" aria-hidden="true">
        <div class="modal-dialog" role="document">
            <div class="modal-content">
                <div class="modal-header">
                    <h5 class="modal-title" id="projectModalLabel">New Project</h5>
                    <button type="button" class="btn-close" data-dismiss="modal" aria-label="Close" onclick="hideProjectModal()"></button>
                </div>
                <div class="modal-body">
                    <div class="row">
                        <input type="hidden" id="projectModalId" value="" />
                        <div class="col-sm-12 mb-3 form-group">
                            <label for="projectModalName" class="mb-1">Project Name</label>
                            <input class="form-control" type="text" style="pointer-events: auto;" id="projectModalName" />
                        </div>
                    </div>
                </div>
                <div class="modal-footer">
                    <button type="button" class="btn btn-secondary" data-dismiss="modal" onclick="hideProjectModal()">Close</button>
                    <button type="button" class="btn btn-primary" onclick="submitProject()">Create Project</button>
                </div>
            </div>
        </div>
    </div>
    

    
    
    
    <!-- <script type="text/javascript" src="https://cdnjs.cloudflare.com/ajax/libs/jquery.inputmask/3.3.4/jquery.inputmask.bundle.min.js"></script> -->
    <script type="text/javascript">
        var projectsTable = $('#projects-table');
        var projectsDatatable = null;
        var projects = {}

        var modal = $('#projectModal');
        var modalId = $('#projectModalId');
        var modalName = $('#projectModalName');
        var modalQueueName = $('#projectModalQueueName');
        var modalScript = $('#projectModalScript');

        modal.on('hidden.bs.modal', function() {
            modalId.val('');
            modalName.val('');
            modalQueueName.val('');
            modalScript.val('');
        });

        modal.on('hidden.modal', function() {
            modalId.val('');
            modalName.val('');
            modalQueueName.val('');
            modalScript.val('');
        });

        function showProjectModal(){
            $("#projectModal").modal("show");
        }

        function hideProjectModal(){
            $("#projectModal").modal("hide");
        }


        function submitProject() {
            if (modalName.val() === null || modalName.val() === '') {
                showError('You must provide a name for the task');
                return;
            }
            if (modalQueueName.val() === null || modalQueueName.val() === '') {
                showError('You must provide a queue name for the task');
                return;
            }
            if (modalScript.val() === null || modalScript.val() === '') {
                showError('You must provide a script for the task');
                return;
            }
            var data = {
                'name': modalName.val(),
            }
            if (modalId.val() !== null && modalId.val() !== '') {
                data['id'] = modalId.val()
            }
            $.ajax({
                type: 'POST',
                url: '<?= $rootURL ?>/projects/save',
                data: data,
                dataType: 'json',
                success: function(data) {
                    $("#projectModal").modal("hide");
                    showSuccess('Successfully created project');
                    projectsDatatable.ajax.reload(null, false);
                },
                error: function(xhr, textStatus, errorThrown) {
                    if (xhr.responseJSON && xhr.responseJSON.error) {
                        showError(xhr.responseJSON.error);
                    } else {
                        showError("Error submitting project. Try again...");
                    }
                }
            });
        }


        
   
        function deleteProject(id) {
            if (id !== null && id !== '') {
                var project = projects[id];
                confirmModalTitle.html('Confirm Project Deletion');
                confirmModalInternalId.val(id);
                confirmModalTextSpan.html("Are you sure you wish to delete the project [" + project['name'] + "]");
            }
            confirmModal.modal('show');
        }


        function confirmDelete() {
            if (confirmModalInternalId.val() === null || confirmModalInternalId.val() === '') {
                showError('You must supply a project internal id to delete');
                return;
            }
            $.ajax({
                method: "post",
                url: '<?= $rootURL ?>/projects/delete',
                data: {
                    'id': confirmModalInternalId.val()
                },
                dataType: 'json',
                success: function(data) {
                    showSuccess('Successfully deleted project');
                    projectsDatatable.ajax.reload( null, false );
                    confirmModal.modal('hide');
                },
                error: function(xhr, status, error) {
                    if (xhr.responseJSON && xhr.responseJSON.error) {
                        showError(xhr.responseJSON.error);
                    } else {
                        showError("Error deleting project. Try again...");
                    }
                }
            });
        }

        $(function() {
            confirmModalButton.on('click', function() {
                confirmDelete();
            });


            projectsDatatable = projectsTable.DataTable({
                preDrawCallback: function (settings) {
                    var api = new $.fn.dataTable.Api(settings);
                    var pagination = $(this)
                        .closest('.dataTables_wrapper')
                        .find('.dataTables_paginate');
                    pagination.toggle(api.page.info().pages > 1);
                },
                serverSide: true,
                processing: true,
                bInfo : false, // hide "Showing m of n entries"
                ajax: {
                    url: "<?= $rootURL ?>/projects/list",
                },
                order: [[ 0, "asc" ]],
                responsive: true,
                buttons: [
                    //'colvis'
                ],
                columnDefs: [
                    {
                        className: "dt-center",
                        targets: [0, 1]
                    },
                    {
                        orderable: false,
                        targets: [1]
                    },
                    // {
                    //     visible: false,
                    //     targets: []
                    // }
                ],
                language: {
                    emptyTable: "You have no Projects"
                },
                pagingType: "full_numbers",
                autoWidth: true,
                columns: [
                    
                    {
                        data: null,
                        render: function ( data ) {
                            return `<a href="<?= $rootURL ?>/projects/${data.id}/details">${data.name}</a>`;
                        }
                    },
                    {
                        data: null,
                        render: function ( data ) {
                            var html = "";
                            html += "<button class='btn btn-danger btn-xs' onclick='deleteProject(\"" + data.id + "\");'>" +
                                "<span class='fas fa-trash' data-toggle='tooltip' data-placement='left' title='Delete Project'></span>" +
                                "</button>";
                            
                            return html;
                        }
                    }
                ]
            });
            projectsDatatable.buttons().container().addClass('float-left');
            $('.dt-buttons').addClass('btn-group-sm');
            $('.dt-buttons div').addClass('btn-group-sm');
            projectsTable.on('xhr.dt', function (e, settings, data) {
                projects = {};
                if (data){
                    $.each(data.data, function(i, v) {
                        projects[v.id] = v;
                    });
                }
            });
        });


        function toggleLoadingScreenOverlay() {
            if ($('#cover-spin').is(':visible')){
                $('#cover-spin').hide();
            } else {
                $('#cover-spin').show();
            }
            
        }    

    </script>


<?php
include_once __DIR__ . '/../_footer.php';