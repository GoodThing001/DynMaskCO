
%% 文件：main_medical_balanced_full.m
function [pareto_front, convergence_data, best_solution, detailed_info] = main_medical_balanced_full(input_params)
% 医疗冷链多配送中心路径优化主函数（完整版）- 开放式路径支持
% 输入参数：
%   input_params - 可选，参数结构体，可覆盖默认参数
% 输出参数：
%   pareto_front - Pareto前沿，[成本, 满意度]
%   convergence_data - 收敛数据
%   best_solution - 最优解染色体
%   detailed_info - 详细信息结构体

fprintf('=== 医疗冷链多配送中心路径优化 (完整版) ===\n');
fprintf('运行时间: %s\n', datestr(now, 'yyyy-mm-dd HH:MM:SS'));
fprintf('功能特点: 开放式路径(可返回任意配送中心) + 负载均衡\n\n');

start_total_time = tic;

%% 1. 加载模型参数
fprintf('1. 加载模型参数...\n');
try
    params = medical_model_params_enhanced();
    % 确保有负载均衡参数
    if ~isfield(params, 'balance_weight')
        params.balance_weight = 0.5;
    end
catch ME
    fprintf('   ⚠ 使用改进的参数模型失败: %s\n', ME.message);
    fprintf('   → 使用默认参数\n');
    params = get_balanced_params();
end

% 如果有输入参数，覆盖默认参数
if nargin > 0 && ~isempty(input_params)
    fprintf('   → 应用自定义参数\n');
    input_fields = fieldnames(input_params);
    for i = 1:length(input_fields)
        field_name = input_fields{i};
        params.(field_name) = input_params.(field_name);
    end
end

% 显示关键参数
fprintf('   车辆容量: %.0f件\n', params.Q_vehicle);
fprintf('   最大距离: %.0fkm\n', params.D_max);
fprintf('   负载均衡权重: %.2f\n', params.balance_weight);
fprintf('   算法迭代: %d代\n', params.max_gen);
fprintf('   种群大小: %d\n\n', params.pop_size);

%% 2. 读取数据文件
fprintf('2. 读取数据文件...\n');
try
    % 读取距离矩阵
    if exist('相对距离.xlsx', 'file')
        dist_matrix = readmatrix('相对距离.xlsx');
        fprintf('   ✓ 已加载距离矩阵: %d x %d\n', size(dist_matrix, 1), size(dist_matrix, 2));
    else
        error('距离矩阵文件不存在');
    end
    
    % 读取节点信息
    if exist('节点信息.xlsx', 'file')
        node_data = readtable('节点信息.xlsx');
        fprintf('   ✓ 已加载节点信息: %d行\n', height(node_data));
    else
        error('节点信息文件不存在');
    end
    
catch ME
    fprintf('   ✗ 读取数据失败: %s\n', ME.message);
    fprintf('   → 创建模拟数据...\n');
    [dist_matrix, node_data] = create_sample_data();
    fprintf('   ✓ 模拟数据创建完成\n');
end

%% 3. 数据验证和预处理
fprintf('3. 数据验证和预处理...\n');

% 验证距离矩阵
if size(dist_matrix, 1) < 69 || size(dist_matrix, 2) < 69
    fprintf('   ⚠ 距离矩阵大小不足，调整到69x69\n');
    [m, n] = size(dist_matrix);
    if m < 69, m = 69; end
    if n < 69, n = 69; end
    new_dist = zeros(m, n);
    new_dist(1:size(dist_matrix,1), 1:size(dist_matrix,2)) = dist_matrix;
    dist_matrix = new_dist;
end

% 验证节点数据
if istable(node_data)
    fprintf('   → 节点数据格式: 表格，%d行，%d列\n', height(node_data), width(node_data));
    
    % 检查必须的列
    required_columns = {'demand'};
    missing_columns = {};
    for i = 1:length(required_columns)
        if ~ismember(required_columns{i}, node_data.Properties.VariableNames)
            missing_columns{end+1} = required_columns{i};
        end
    end
    
    if ~isempty(missing_columns)
        fprintf('   ⚠ 缺少列: %s\n', strjoin(missing_columns, ', '));
        
        % 创建缺失的列
        for i = 1:length(missing_columns)
            if strcmp(missing_columns{i}, 'demand')
                node_data.demand = randi([5, 50], height(node_data), 1);
                fprintf('   → 已创建模拟需求列\n');
            end
        end
    end
    
    demands = node_data{:, 'demand'};
    
else
    fprintf('   ⚠ 节点数据不是表格格式，转换为表格\n');
    demands = node_data.demand;
    node_table = table();
    node_table.demand = demands(:);
    node_data = node_table;
end

%% 4. 问题设置
fprintf('4. 问题设置...\n');

% 配送中心定义
depots = [1, 2];  % 配送中心1和2
customer_indices = 3:69;  % 客户编号3-69
num_customers = length(customer_indices);

fprintf('   配送中心: [%d %d]\n', depots);
fprintf('   客户点数量: %d\n', num_customers);
fprintf('   客户点编号: %d 到 %d\n', customer_indices(1), customer_indices(end));

% 计算需求统计
total_demand = sum(demands(customer_indices));
min_vehicles = ceil(total_demand / params.Q_vehicle);
avg_demand = mean(demands(customer_indices));
max_demand = max(demands(customer_indices));

fprintf('   总需求: %.2f件\n', total_demand);
fprintf('   平均需求: %.2f件/客户\n', avg_demand);
fprintf('   最大需求: %.2f件\n', max_demand);
fprintf('   理论最少车辆: %d辆\n', min_vehicles);
fprintf('   单车最大容量: %.0f件\n', params.Q_vehicle);
fprintf('   单车最大距离: %.0fkm\n\n', params.D_max);

% 设置决策变量和目标数
V = num_customers;  % 决策变量数 = 客户数
M = 2;  % 目标数: 成本 + 满意度
params.V = V;
params.M = M;

fprintf('5. 算法参数确认:\n');
fprintf('   决策变量维度 V = %d\n', V);
fprintf('   目标数 M = %d\n', M);
fprintf('   交叉概率: %.2f\n', params.crossover_rate);
fprintf('   变异概率: %.2f\n', params.mutation_rate);
fprintf('   局部搜索概率: %.2f\n', params.local_search_rate);
fprintf('   锦标赛大小: %d\n\n', params.tournament_size);

%% 5. 目标函数测试
fprintf('6. 目标函数测试...\n');
try
    % 创建测试个体
    test_individual = customer_indices(randperm(num_customers));
    test_individual = test_individual(1:min(30, length(test_individual)));
    
    % 测试目标函数
    test_obj = evaluate_objective_medical_improved(test_individual, dist_matrix, node_data, params);
    fprintf('   ✓ 目标函数测试成功！\n');
    fprintf('     测试结果: 成本=%.2f元, 满意度=%.4f\n', test_obj(1), 1-test_obj(2));
    
    % 测试路径生成
    [test_route, test_paths, test_info] = generate_open_routes(test_individual, dist_matrix, node_data, params);
    fprintf('   ✓ 路径生成测试成功！\n');
    fprintf('     生成路径数: %d\n', test_info.vehicle_count);
    
    if ~isempty(test_paths)
        fprintf('     首条路径: ');
        fprintf('%d ', test_paths{1}(1:min(10, length(test_paths{1}))));
        if length(test_paths{1}) > 10, fprintf('...'); end
        fprintf('\n');
    end
    
catch ME
    fprintf('   ✗ 目标函数测试失败: %s\n', ME.message);
    fprintf('   → 将跳过某些功能\n');
end

%% 6. 初始化种群
fprintf('\n7. 初始化种群...\n');
init_start_time = tic;

try
    chromosome = initialize_variables_medical_improved(params.pop_size, M, V, dist_matrix, node_data, params);
    init_time = toc(init_start_time);
    fprintf('   ✓ 种群初始化完成\n');
    fprintf('     耗时: %.2f秒\n', init_time);
    fprintf('     种群大小: %d x %d\n', size(chromosome, 1), size(chromosome, 2));
    
catch ME
    fprintf('   ✗ 种群初始化失败: %s\n', ME.message);
    fprintf('   → 使用随机初始化\n');
    
    % 简单随机初始化
    chromosome = zeros(params.pop_size, V+M+2);
    for i = 1:params.pop_size
        individual = customer_indices(randperm(num_customers));
        objectives = evaluate_objective_medical_improved(individual, dist_matrix, node_data, params);
        chromosome(i, 1:V) = individual;
        chromosome(i, V+1:V+M) = objectives;
    end
    init_time = toc(init_start_time);
    fprintf('   → 使用简单随机初始化完成\n');
end

%% 7. 非支配排序
fprintf('\n8. 执行非支配排序...\n');
sort_start_time = tic;
try
    chromosome = non_domination_sort_mod_enhanced(chromosome, M, V);
    sort_time = toc(sort_start_time);
    fprintf('   ✓ 非支配排序完成\n');
    fprintf('     耗时: %.2f秒\n', sort_time);
catch ME
    fprintf('   ✗ 非支配排序失败: %s\n', ME.message);
    % 简单排序
    [~, idx] = sort(chromosome(:, V+1));
    chromosome = chromosome(idx, :);
    sort_time = toc(sort_start_time);
    fprintf('   → 使用简单排序替代\n');
end

%% 8. 记录收敛数据
fprintf('\n9. 准备记录收敛数据...\n');

% 初始化记录数组
max_gen = params.max_gen;
best_solutions = zeros(max_gen, V+M+2);
avg_solutions = zeros(max_gen, 2);
diversity_metrics = zeros(max_gen, 1);
mutation_rates = zeros(max_gen, 1);
vehicle_counts = zeros(max_gen, 1);
cost_history = zeros(max_gen, 5);  % 存储不同类型的成本
time_history = zeros(max_gen, 1);

% 初始记录
best_solutions(1, :) = chromosome(1, :);
avg_solutions(1, 1) = mean(chromosome(:, V+1));
avg_solutions(1, 2) = mean(1 - chromosome(:, V+2));
diversity_metrics(1) = calculate_population_diversity(chromosome(:, 1:V));

%% 9. 主循环 - NSGA-II优化
fprintf('\n10. 开始NSGA-II优化主循环...\n');
fprintf('   =========================================\n');

optimization_start_time = tic;

for gen = 1:max_gen
    iter_start = tic;
    
    % 显示进度
    if mod(gen, 10) == 0 || gen == 1 || gen == max_gen
        fprintf('   迭代 [%3d/%3d]', gen, max_gen);
    end
    
    % 自适应变异率
    if isfield(params, 'mutation_adaptive') && params.mutation_adaptive
        current_mutation = params.mutation_init * (params.mutation_decay^(gen-1));
        current_mutation = max(current_mutation, params.mutation_min);
    else
        current_mutation = params.mutation_rate;
    end
    mutation_rates(gen) = current_mutation;
    
    % 计算种群多样性
    diversity_metrics(gen) = calculate_population_diversity(chromosome(:, 1:V));
    
    % 竞标赛选择
    pool_size = round(params.pop_size/2);
    parent_chromosome = tournament_selection_enhanced(chromosome, pool_size, ...
        params.tournament_size, M, V);
    
    % 遗传操作生成子代
    offspring_chromosome = genetic_operator_medical_improved(parent_chromosome, M, V, ...
        dist_matrix, node_data, params, gen, current_mutation);
    
    % 合并父代和子代
    [main_pop, ~] = size(chromosome);
    [offspring_pop, offspring_cols] = size(offspring_chromosome);
    
    if offspring_cols < V+M+2
        % 如果子代列数不够，扩展
        temp = zeros(offspring_pop, V+M+2);
        temp(:, 1:offspring_cols) = offspring_chromosome;
        offspring_chromosome = temp;
    end
    
    intermediate_chromosome = [chromosome; offspring_chromosome];
    
    % 非支配排序
    try
        intermediate_chromosome = non_domination_sort_mod_enhanced(intermediate_chromosome, M, V);
    catch ME
        fprintf('\n   ⚠ 第%d代非支配排序失败: %s\n', gen, ME.message);
    end
    
    % 选择新一代种群
    chromosome = replace_chromosome_enhanced(intermediate_chromosome, M, V, ...
        params.pop_size, gen, max_gen);
    
    % 局部搜索
    if isfield(params, 'local_search_rate') && gen >= params.local_search_gen && ...
            rand < params.local_search_rate
        try
            chromosome = apply_local_search(chromosome, M, V, dist_matrix, node_data, params);
        catch
            % 局部搜索失败不影响主流程
        end
    end
    
    % 记录当前代信息
    best_solutions(gen, :) = chromosome(1, :);
    avg_solutions(gen, 1) = mean(chromosome(:, V+1));
    avg_solutions(gen, 2) = mean(1 - chromosome(:, V+2));
    
   %% 修复第348行附近的代码
%% 【修复】车辆数记录逻辑 - 主循环
% 记录车辆数
try
    % 直接调用函数获取 load_info 结构体
    [~, ~, load_info] = get_best_solution_info_improved(...
        chromosome(1, 1:V), dist_matrix, node_data, params);
    
    % 现在 load_info 里一定有 vehicle_count 字段
    if isstruct(load_info) && isfield(load_info, 'vehicle_count')
        vehicle_counts(gen) = load_info.vehicle_count;
    else
        vehicle_counts(gen) = 0; % 安全兜底
    end
    
catch ME
    fprintf(' 第 %d 代车辆数计算出错: %s\n', gen, ME.message);
    vehicle_counts(gen) = NaN; 
end
    
    % 记录时间
    time_history(gen) = toc(iter_start);
    
    % 显示进度信息
    if mod(gen, 10) == 0 || gen == 1 || gen == max_gen
        best_cost = chromosome(1, V+1);
        best_satisfaction = 1 - chromosome(1, V+2);
        iter_time = time_history(gen);
        
        fprintf('   成本: %9.2f, 满意度: %.4f, 车辆: %d, 耗时: %.2fs\n', ...
            best_cost, best_satisfaction, vehicle_counts(gen), iter_time);
    end
    
    % 每50代显示详细统计
    if mod(gen, 50) == 0
        avg_time = mean(time_history(1:gen));
        est_remaining = avg_time * (max_gen - gen);
        fprintf('   [进度 %.1f%%] 预估剩余时间: %.1f分钟\n', ...
            gen/max_gen*100, est_remaining/60);
    end
end

optimization_time = toc(optimization_start_time);
fprintf('   =========================================\n');
fprintf('   ✓ 优化完成，总耗时: %.2f秒 (约%.1f分钟)\n\n', ...
    optimization_time, optimization_time/60);

%% 10. 提取结果
fprintf('11. 提取优化结果...\n');

% 获取Pareto前沿
pareto_indices = find(chromosome(:, V+M+1) == 1);
if ~isempty(pareto_indices)
    pareto_front_full = chromosome(pareto_indices, :);
    
    % 按成本排序
    [~, sort_idx] = sort(pareto_front_full(:, V+1));
    pareto_front_sorted = pareto_front_full(sort_idx, :);
    
    % 提取目标和排序
    pareto_front = [pareto_front_sorted(:, V+1), 1-pareto_front_sorted(:, V+2)];
    num_pareto = size(pareto_front, 1);
    
    fprintf('   ✓ 找到 %d 个Pareto最优解\n', num_pareto);
else
    pareto_front = [];
    pareto_front_sorted = [];
    num_pareto = 0;
    fprintf('   ⚠ 未找到Pareto前沿\n');
end

% 获取最优解 [修复版]
best_solution = chromosome(1, 1:V);
best_cost = chromosome(1, V+1);
best_satisfaction = 1 - chromosome(1, V+2);

% --- 关键修复：重新计算最优解信息以获取准确的 load_info ---
% 注意：这里调用的是 get_best_solution_info_improved，确保返回 load_info
[best_route, best_paths, best_info] = get_best_solution_info_improved(...
    best_solution, dist_matrix, node_data, params);

% --- 关键修复：从 best_info 中提取车辆数 ---
if isstruct(best_info) && isfield(best_info, 'vehicle_count')
    num_vehicles = best_info.vehicle_count; 
else
    num_vehicles = length(best_paths); % 兜底方案：如果结构体没数据，就数路径个数
end

% --- 关键修复：计算统计指标（使用 best_info 中的数据） ---
if num_vehicles > 0 && isfield(best_info, 'vehicle_loads')
    % 从结构体直接获取负载数据
    avg_load = mean(best_info.vehicle_loads);
    load_std = std(best_info.vehicle_loads);
    
    % 防止除以0
    if avg_load > 0
        load_cv = load_std / avg_load;
    else
        load_cv = 0;
    end
    
    % 如果有距离数据，也一并提取
    if isfield(best_info, 'vehicle_distances')
        total_distance = sum(best_info.vehicle_distances);
        avg_distance = mean(best_info.vehicle_distances);
    end
else
    % 如果没有数据，给默认值
    avg_load = 0;
    load_std = 0;
    load_cv = 0;
    total_distance = 0;
    avg_distance = 0;
end

%% 11. 准备输出数据
fprintf('\n12. 准备输出数据...\n');

% 收敛数据
convergence_data = struct();
convergence_data.generation = (1:max_gen)';
convergence_data.best_costs = best_solutions(:, V+1);
convergence_data.best_satisfactions = 1 - best_solutions(:, V+2);
convergence_data.avg_costs = avg_solutions(:, 1);
convergence_data.avg_satisfactions = avg_solutions(:, 2);
convergence_data.diversity = diversity_metrics;
convergence_data.mutation_rates = mutation_rates;
convergence_data.vehicle_counts = vehicle_counts;
convergence_data.iteration_times = time_history;

% 详细信息
detailed_info = struct();
detailed_info.best_individual = best_solution;
detailed_info.best_cost = best_cost;
detailed_info.best_satisfaction = best_satisfaction;
detailed_info.num_vehicles = num_vehicles;
detailed_info.avg_load = avg_load;
detailed_info.avg_distance = avg_distance;
detailed_info.best_paths = best_paths;
detailed_info.best_route = best_route;
detailed_info.params = params;
detailed_info.depots = depots;
detailed_info.customer_indices = customer_indices;
detailed_info.total_demand = total_demand;
detailed_info.min_vehicles_required = min_vehicles;

if ~isempty(best_info)
    if isfield(best_info, 'vehicle_loads')
        detailed_info.vehicle_loads = best_info.vehicle_loads;
    end
    if isfield(best_info, 'vehicle_distances')
        detailed_info.vehicle_distances = best_info.vehicle_distances;
    end
    if isfield(best_info, 'vehicle_depots')
        detailed_info.vehicle_depots = best_info.vehicle_depots;
    end
end

%% 修复第519-522行附近的代码
fprintf('\n13. Pareto最优解列表:\n');
fprintf('   No. | 总成本(元) | 1-满意度 | 客户满意度 | 车辆数\n');
fprintf('   ----|------------|----------|------------|-------\n');

if num_pareto > 0
    for i = 1:min(10, num_pareto)
        cost = pareto_front(i, 1);
        satisfaction = pareto_front(i, 2);
        
        % 修复：获取车辆数，而不是paths
        if ~isempty(pareto_front_sorted)
            [~, ~, route_info] = get_best_solution_info_improved(...
                pareto_front_sorted(i, 1:V), dist_matrix, node_data, params);
            if isstruct(route_info) && isfield(route_info, 'vehicle_count')
                vehicle_count = route_info.vehicle_count;
            else
                % 如果route_info为空，则通过paths计算
                [~, paths, ~] = get_best_solution_info_improved(...
                    pareto_front_sorted(i, 1:V), dist_matrix, node_data, params);
                if ~isempty(paths)
                    vehicle_count = length(paths);
                else
                    vehicle_count = 0;
                end
            end
        else
            vehicle_count = 0;
        end
        
        fprintf('   %3d | %10.2f | %8.4f | %10.4f | %3d\n', ...
            i, cost, 1-satisfaction, satisfaction, vehicle_count);
    end
    
    if num_pareto > 10
        fprintf('   ... 还有%d个解未显示\n', num_pareto - 10);
    end
end
%% 13. 自动生成结果文件
fprintf('\n14. 生成结果文件...\n');
try
    % 保存迭代历史
    iteration_table = table(convergence_data.generation, ...
        convergence_data.best_costs, convergence_data.best_satisfactions, ...
        convergence_data.avg_costs, convergence_data.avg_satisfactions, ...
        convergence_data.diversity, convergence_data.mutation_rates, ...
        convergence_data.vehicle_counts, convergence_data.iteration_times, ...
        'VariableNames', {'Generation', 'BestCost', 'BestSatisfaction', ...
        'AvgCost', 'AvgSatisfaction', 'Diversity', 'MutationRate', ...
        'VehicleCount', 'IterationTime'});
    
    writetable(iteration_table, 'iteration_history_full.xlsx');
    fprintf('   ✓ 迭代历史已保存: iteration_history_full.xlsx\n');
    
    % 保存Pareto前沿
    if ~isempty(pareto_front)
        pareto_table = array2table(pareto_front, ...
            'VariableNames', {'TotalCost', 'Satisfaction'});
        writetable(pareto_table, 'pareto_front_full.xlsx');
        fprintf('   ✓ Pareto前沿已保存: pareto_front_full.xlsx\n');
    end
    
    % 保存最优解详情
    detail_table = analyze_balanced_solution(best_solution, dist_matrix, node_data, params);
    if ~isempty(detail_table)
        writetable(detail_table, 'best_solution_detail_full.xlsx');
        fprintf('   ✓ 最优解详情已保存: best_solution_detail_full.xlsx\n');
        
        % 显示最优解路径详情
        fprintf('\n   最优解路径详情:\n');
        disp(detail_table);
    end
    
    % 保存参数配置
    param_fields = fieldnames(params);
    param_values = cell(length(param_fields), 1);
    for i = 1:length(param_fields)
        param_values{i} = params.(param_fields{i});
    end
    param_table = table(param_fields, param_values, 'VariableNames', {'Parameter', 'Value'});
    writetable(param_table, 'parameter_settings.xlsx');
    fprintf('   ✓ 参数设置已保存: parameter_settings.xlsx\n');
    
    % 保存完整路径编码
    if ~isempty(best_route)
        route_str = strrep(num2str(best_route), '  ', ' ');
        fid = fopen('optimal_route.txt', 'w');
        fprintf(fid, '最优配送路径编码（0表示路径分隔符）:\n\n');
        fprintf(fid, '%s\n', route_str);
        fprintf(fid, '\n\n路径说明:\n');
        fprintf(fid, '格式: 起始配送中心 - 客户序列 - 返回配送中心\n');
        fprintf(fid, '示例: 1-3-5-7-2 表示从配送中心1出发，访问客户3,5,7，返回配送中心2\n\n');
        
        fprintf(fid, '详细路径分解:\n');
        for k = 1:length(best_paths)
            path_str = strrep(num2str(best_paths{k}), '  ', '-');
            fprintf(fid, '车辆%d: %s\n', k, path_str);
        end
        fclose(fid);
        fprintf('   ✓ 路径编码已保存: optimal_route.txt\n');
    end
    
    % 保存MAT文件
    save('optimization_results.mat', 'pareto_front', 'convergence_data', ...
        'best_solution', 'detailed_info', 'params', '-v7.3');
    fprintf('   ✓ 完整结果已保存: optimization_results.mat\n');
    
catch ME
    fprintf('   ⚠ 保存结果时出错: %s\n', ME.message);
end

%% 14. 自动绘图
fprintf('\n15. 生成可视化图表...\n');
try
    % 创建主结果图
    figure('Position', [50, 50, 1400, 900], 'Name', '医疗冷链多配送中心路径优化结果', 'NumberTitle', 'off');
    
    % 1. Pareto前沿
    subplot(3,3,1);
    if ~isempty(pareto_front)
        plot(pareto_front(:,2), pareto_front(:,1), 'bo-', 'LineWidth', 1.5, 'MarkerSize', 8);
        hold on;
        plot(best_satisfaction, best_cost, 'r*', 'MarkerSize', 15, 'LineWidth', 2);
        xlabel('客户满意度');
        ylabel('总成本 (元)');
        title('Pareto最优前沿');
        legend('Pareto解', '最优解', 'Location', 'best');
        grid on;
    end
    
    % 2. 成本收敛曲线
    subplot(3,3,2);
    plot(convergence_data.generation, convergence_data.best_costs, 'b-', 'LineWidth', 2);
    hold on;
    plot(convergence_data.generation, convergence_data.avg_costs, 'r--', 'LineWidth', 1.5);
    xlabel('迭代次数');
    ylabel('总成本 (元)');
    title('成本收敛曲线');
    legend('最优成本', '平均成本', 'Location', 'best');
    grid on;
    
    % 3. 满意度收敛曲线
    subplot(3,3,3);
    plot(convergence_data.generation, convergence_data.best_satisfactions, 'g-', 'LineWidth', 2);
    hold on;
    plot(convergence_data.generation, convergence_data.avg_satisfactions, 'm--', 'LineWidth', 1.5);
    xlabel('迭代次数');
    ylabel('客户满意度');
    title('满意度收敛曲线');
    legend('最优满意度', '平均满意度', 'Location', 'best');
    grid on;
    
    % 4. 车辆数变化
    subplot(3,3,4);
    plot(convergence_data.generation, convergence_data.vehicle_counts, 'c-', 'LineWidth', 2);
    xlabel('迭代次数');
    ylabel('车辆数');
    title('车辆数变化');
    grid on;
    
    % 5. 种群多样性
    subplot(3,3,5);
    plot(convergence_data.generation, convergence_data.diversity, 'k-', 'LineWidth', 2);
    xlabel('迭代次数');
    ylabel('种群多样性');
    title('种群多样性变化');
    grid on;
    
    % 6. 变异率变化
    subplot(3,3,6);
    plot(convergence_data.generation, convergence_data.mutation_rates, 'r-', 'LineWidth', 2);
    xlabel('迭代次数');
    ylabel('变异率');
    title('自适应变异率');
    grid on;
    
    % 7. 负载分布
    subplot(3,3,7);
    if isfield(detailed_info, 'vehicle_loads') && ~isempty(detailed_info.vehicle_loads)
        bar(detailed_info.vehicle_loads, 'FaceColor', [0.2, 0.6, 0.8]);
        hold on;
        yline(params.Q_vehicle, 'r--', 'LineWidth', 2, 'Label', '容量上限');
        xlabel('车辆编号');
        ylabel('负载量');
        if isfield(detailed_info, 'vehicle_loads')
            cv = std(detailed_info.vehicle_loads) / mean(detailed_info.vehicle_loads);
            title(sprintf('车辆负载分布 (CV=%.3f)', cv));
        else
            title('车辆负载分布');
        end
        grid on;
    end
    
    % 8. 行驶距离分布
    subplot(3,3,8);
    if isfield(detailed_info, 'vehicle_distances') && ~isempty(detailed_info.vehicle_distances)
        bar(detailed_info.vehicle_distances, 'FaceColor', [0.8, 0.4, 0.2]);
        hold on;
        yline(params.D_max, 'r--', 'LineWidth', 2, 'Label', '距离上限');
        xlabel('车辆编号');
        ylabel('行驶距离 (km)');
        if isfield(detailed_info, 'vehicle_distances')
            cv = std(detailed_info.vehicle_distances) / mean(detailed_info.vehicle_distances);
            title(sprintf('行驶距离分布 (CV=%.3f)', cv));
        else
            title('行驶距离分布');
        end
        grid on;
    end
    
    % 9. 配送中心使用统计
    subplot(3,3,9);
    if isfield(detailed_info, 'vehicle_depots') && ~isempty(detailed_info.vehicle_depots)
        start_counts = [0, 0];
        end_counts = [0, 0];
        
        for k = 1:length(detailed_info.vehicle_depots)
            depots = detailed_info.vehicle_depots{k};
            if depots(1) == 1, start_counts(1) = start_counts(1) + 1; end
            if depots(1) == 2, start_counts(2) = start_counts(2) + 1; end
            if depots(2) == 1, end_counts(1) = end_counts(1) + 1; end
            if depots(2) == 2, end_counts(2) = end_counts(2) + 1; end
        end
        
        bar_data = [start_counts; end_counts]';
        h = bar(1:2, bar_data);
        set(h(1), 'FaceColor', [0.2, 0.6, 0.8]);
        set(h(2), 'FaceColor', [0.8, 0.4, 0.2]);
        xlabel('配送中心');
        ylabel('车辆数');
        set(gca, 'XTickLabel', {'DC1', 'DC2'});
        legend('出发', '返回', 'Location', 'best');
        title('配送中心使用统计');
        grid on;
    end
    
    % 保存图表
    saveas(gcf, 'optimization_results.png');
    fprintf('   ✓ 图表已保存: optimization_results.png\n');
    
catch ME
    fprintf('   ⚠ 绘图时出错: %s\n', ME.message);
end

%% 15. 绘制路径图
fprintf('\n16. 绘制最优配送路径图...\n');
try
    figure('Position', [100, 100, 1200, 800], 'Name', '最优配送路径图', 'NumberTitle', 'off');
    plot_solution_path(best_solution, dist_matrix, node_data, params);
    saveas(gcf, 'optimal_routes.png');
    fprintf('   ✓ 路径图已保存: optimal_routes.png\n');
catch ME
    fprintf('   ⚠ 绘制路径图时出错: %s\n', ME.message);
end

%% 16. 性能评估
fprintf('\n17. 性能评估:\n');
total_time = toc(start_total_time);

fprintf('   总计算时间: %.2f秒 (%.1f分钟)\n', total_time, total_time/60);
fprintf('   平均每代时间: %.3f秒\n', mean(time_history(time_history>0)));
fprintf('   优化代数: %d代\n', max_gen);
fprintf('   种群大小: %d\n', params.pop_size);
fprintf('   Pareto解数量: %d\n', num_pareto);
fprintf('   最优成本: %.2f元\n', best_cost);
fprintf('   最优满意度: %.4f\n', best_satisfaction);
fprintf('   使用车辆数: %d辆\n', num_vehicles);

if ~isempty(best_paths)
    total_distance = 0;
    for k = 1:length(best_paths)
        path = best_paths{k};
        for i = 1:length(path)-1
            if path(i) <= size(dist_matrix,1) && path(i+1) <= size(dist_matrix,2)
                total_distance = total_distance + dist_matrix(path(i), path(i+1));
            end
        end
    end
    fprintf('   总行驶距离: %.2fkm\n', total_distance);
    fprintf('   平均单车距离: %.2fkm\n', total_distance/num_vehicles);
end

%% 17. 程序结束
fprintf('\n==============================\n');
fprintf('优化完成！\n');
fprintf('结果文件已保存到当前目录。\n');
fprintf('运行时间: %s\n', datestr(now, 'yyyy-mm-dd HH:MM:SS'));
fprintf('总耗时: %.2f秒\n', total_time);
fprintf('==============================\n\n');

end  % 主函数结束



%% 辅助函数
function [dist_matrix, node_data] = create_sample_data()
% 创建模拟数据
    fprintf('   创建69个节点的模拟数据...\n');
    
    % 创建距离矩阵
    n_nodes = 69;
    dist_matrix = zeros(n_nodes, n_nodes);
    
    % 随机生成距离
    for i = 1:n_nodes
        for j = i+1:n_nodes
            d = rand * 100;  % 0-100之间的随机距离
            dist_matrix(i, j) = d;
            dist_matrix(j, i) = d;
        end
    end
    
    % 对角线上为0
    for i = 1:n_nodes
        dist_matrix(i, i) = 0;
    end
    
    % 创建节点数据
    node_data = table();
    node_data.demand = zeros(n_nodes, 1);
    node_data.demand(3:end) = randi([5, 50], n_nodes-2, 1);  % 客户点需求
    
    % 添加坐标用于绘图
    node_data.X = rand(n_nodes, 1) * 100;
    node_data.Y = rand(n_nodes, 1) * 100;
    
    fprintf('   模拟数据创建完成\n');
end

function plot_solution_path(individual, dist_matrix, node_data, params)
% 绘制解决方案路径
    
    % 生成路径
    [full_route, paths, load_info] = generate_open_routes(individual, dist_matrix, node_data, params);
    
    if isempty(paths)
        fprintf('无法生成有效路径\n');
        return;
    end
    
    % 获取坐标
    if istable(node_data)
        column_names = node_data.Properties.VariableNames;
        if ismember('X', column_names) && ismember('Y', column_names)
            x_coords = node_data.X;
            y_coords = node_data.Y;
        elseif any(contains(lower(column_names), 'longitude')) && any(contains(lower(column_names), 'latitude'))
            for i = 1:length(column_names)
                if contains(lower(column_names{i}), 'longitude')
                    x_coords = node_data{:, i};
                end
                if contains(lower(column_names{i}), 'latitude')
                    y_coords = node_data{:, i};
                end
            end
        else
            x_coords = 1:height(node_data);
            y_coords = 1:height(node_data);
        end
    else
        x_coords = 1:length(node_data);
        y_coords = 1:length(node_data);
    end
    
    % 创建图形
    hold on;
    grid on;
    box on;
    
    % 绘制配送中心
    scatter(x_coords(1), y_coords(1), 300, [1, 0, 0], 's', 'filled', 'LineWidth', 2, 'MarkerEdgeColor', 'k');
    scatter(x_coords(2), y_coords(2), 300, [1, 0, 0], '^', 'filled', 'LineWidth', 2, 'MarkerEdgeColor', 'k');
    text(x_coords(1), y_coords(1), ' 配送中心1', 'FontSize', 12, 'FontWeight', 'bold', 'Color', 'r');
    text(x_coords(2), y_coords(2), ' 配送中心2', 'FontSize', 12, 'FontWeight', 'bold', 'Color', 'r');
    
    % 绘制客户点
    customer_indices = 3:69;
    scatter(x_coords(customer_indices), y_coords(customer_indices), 100, [0.2, 0.4, 0.8], 'o', 'filled', ...
        'MarkerEdgeColor', 'k', 'LineWidth', 1);
    
    % 绘制路径
    colors = lines(length(paths));
    total_distance = 0;
    
    for k = 1:length(paths)
        path = paths{k};
        if length(path) >= 2
            % 计算路径距离
            path_dist = 0;
            for i = 1:length(path)-1
                if path(i) <= size(dist_matrix,1) && path(i+1) <= size(dist_matrix,2)
                    path_dist = path_dist + dist_matrix(path(i), path(i+1));
                end
            end
            total_distance = total_distance + path_dist;
            
            % 绘制路径
            x_path = x_coords(path);
            y_path = y_coords(path);
            
            plot(x_path, y_path, 'Color', colors(k,:), 'LineWidth', 2.5, 'LineStyle', '-');
            
            % 标注车辆信息
            if length(x_path) >= 2
                mid_idx = ceil(length(x_path)/2);
                
                % 显示配送中心信息
                start_depot = path(1);
                end_depot = path(end);
                if start_depot == end_depot
                    depot_str = sprintf('从DC%d返回', start_depot);
                else
                    depot_str = sprintf('DC%d→DC%d', start_depot, end_depot);
                end
                
                text(x_path(mid_idx), y_path(mid_idx), sprintf(' 车辆%d\n %s', k, depot_str), ...
                    'FontSize', 9, 'FontWeight', 'bold', 'Color', colors(k,:), ...
                    'BackgroundColor', [1, 1, 1, 0.7], 'EdgeColor', colors(k,:));
            end
            
            % 在配送中心处标记编号
            text(x_coords(start_depot), y_coords(start_depot), sprintf(' 起点%d', k), ...
                'FontSize', 8, 'Color', colors(k,:));
            text(x_coords(end_depot), y_coords(end_depot), sprintf(' 终点%d', k), ...
                'FontSize', 8, 'Color', colors(k,:));
        end
    end
    
    % 设置坐标轴
    x_margin = (max(x_coords) - min(x_coords)) * 0.1;
    y_margin = (max(y_coords) - min(y_coords)) * 0.1;
    
    if x_margin > 0
        xlim([min(x_coords)-x_margin, max(x_coords)+x_margin]);
    end
    if y_margin > 0
        ylim([min(y_coords)-y_margin, max(y_coords)+y_margin]);
    end
    
    xlabel('X坐标/经度');
    ylabel('Y坐标/纬度');
    title(sprintf('最优配送路径 (共%d辆车, 总距离: %.2f km)', length(paths), total_distance));
    
    % 添加统计信息文本框
    if ~isempty(load_info) && isfield(load_info, 'vehicle_loads')
        stats_str = sprintf('负载统计:\n平均: %.1f\n标准差: %.1f\n变异系数: %.3f', ...
            mean(load_info.vehicle_loads), std(load_info.vehicle_loads), ...
            std(load_info.vehicle_loads)/mean(load_info.vehicle_loads));
        annotation('textbox', [0.15, 0.8, 0.2, 0.1], 'String', stats_str, ...
            'FontSize', 9, 'BackgroundColor', [1, 1, 1, 0.8], 'EdgeColor', 'k');
    end
    
    hold off;
end