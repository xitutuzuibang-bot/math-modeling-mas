function matlab_surface_pair(dataFile, outputDir, labels)
% Reproducible rectangular-grid plot, no toolbox needed.
% CSV columns: x, y, value. Missing/duplicate points fail rather than interpolate.
arguments
    dataFile (1,1) string
    outputDir (1,1) string
    labels (1,3) string
end
T = readtable(dataFile, 'VariableNamingRule', 'preserve');
assert(all(ismember({'x','y','value'}, T.Properties.VariableNames)), 'Required columns: x,y,value');
A = T{:, {'x','y','value'}};
assert(isnumeric(A) && isreal(A) && ~isempty(A) && all(isfinite(A), 'all'), 'Nonfinite/nonreal/nonnumeric data');
[x,~,ix] = unique(A(:,1)); [y,~,iy] = unique(A(:,2));
assert(numel(x)>=2 && numel(y)>=2, 'At least two coordinates per axis required');
n = numel(x)*numel(y);
assert(n <= 1e6 && size(A,1)==n, 'Incomplete or oversized grid; prepare explicit display data');
k = sub2ind([numel(y), numel(x)], iy, ix);
assert(numel(unique(k))==n, 'Duplicate grid coordinates');
Z = zeros(numel(y),numel(x)); Z(k)=A(:,3); [X,Y]=meshgrid(x,y);
if ~isfolder(outputDir), mkdir(outputDir); end
fonts = string(listfonts);
cnFont = "";
for candidate = ["SimSun", "宋体", "Noto Serif CJK SC", "Microsoft YaHei", "微软雅黑"]
    if any(fonts==candidate), cnFont=candidate; break; end
end
assert(any(fonts=="Times New Roman") && strlength(cnFont)>0, 'Required fonts unavailable; choose and record alternatives');
f = figure('Visible','off','Color','w','Units','centimeters','Position',[2 2 17 8]);
cleanup = onCleanup(@() close(f));
tl = tiledlayout(f,1,2,'Padding','compact','TileSpacing','compact');
cmap = [64 95 116;102 138 150;157 182 178;199 206 188;229 214 178]/255;
cmap = interp1(linspace(0,1,5),cmap,linspace(0,1,256));
ax1 = nexttile(tl); surf(ax1,X,Y,Z,'EdgeColor','none'); view(ax1,40,28);
zlabel(ax1,labels(3),'FontName',cnFont,'Interpreter','none','FontSize',10);
title(ax1,'(a) 3D field','FontName','Times New Roman','FontSize',10);
ax2 = nexttile(tl); contourf(ax2,X,Y,Z,14,'LineColor','none');
title(ax2,'(b) Contours','FontName','Times New Roman','FontSize',10);
limits = [min(Z,[],'all'),max(Z,[],'all')];
if limits(1)==limits(2), limits=limits+[-1 1]*max(1,abs(limits(1)))*1e-6; end
for ax=[ax1 ax2]
    set(ax,'FontName','Times New Roman','FontSize',8,'Color','w','XColor',[.16 .20 .24], ...
        'YColor',[.16 .20 .24],'ZColor',[.16 .20 .24],'LineWidth',.7,'Box','on');
    xlabel(ax,labels(1),'FontName',cnFont,'Interpreter','none','FontSize',10);
    ylabel(ax,labels(2),'FontName',cnFont,'Interpreter','none','FontSize',10);
    colormap(ax,cmap); clim(ax,limits); axis(ax,'tight');
end
cb=colorbar(ax2); cb.Label.String=labels(3); cb.Label.Interpreter='none';
cb.FontName='Times New Roman'; cb.FontSize=8; cb.Label.FontName=cnFont; cb.Label.FontSize=10;
drawnow;
exportgraphics(f,fullfile(outputDir,'surface-pair.png'),'Resolution',300,'BackgroundColor','white');
exportgraphics(f,fullfile(outputDir,'surface-pair.pdf'),'ContentType','vector','BackgroundColor','white');
savefig(f,fullfile(outputDir,'surface-pair.fig'));
metadata = struct('release',version('-release'),'version',version,'data_file',dataFile, ...
    'labels',labels,'rows',size(A,1),'grid_shape',size(Z),'color_limits',limits, ...
    'chinese_font',cnFont,'latin_font','Times New Roman','figure_cm',[17 8],'minimum_font_pt',8,'interpolation','none','visual_review','pending');
fid=fopen(fullfile(outputDir,'matlab-render.json'),'w','n','UTF-8');
assert(fid>=0,'Cannot write render metadata');
closer=onCleanup(@() fclose(fid));
fprintf(fid,'%s',jsonencode(metadata,PrettyPrint=true));
end
